#!/usr/bin/env python3
"""Shared process, argv, and completion-state helpers for assistant tmux scripts."""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import math
import os
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from assistant_completion_state import server_state_dir
from assistant_restore_args import is_uuid


STATE_DIR = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "codex-tmux-status"
CLAUDE_STATE_DIR = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "claude-tmux-status"
PROCESS_START_GRANULARITY_SECONDS = 1.0
SPINNER_PREFIXES = tuple(f"{char} " for char in "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏⠐")


def shell_words(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def command_name(command: str) -> str:
    words = shell_words(command)
    return Path(words[0]).name if words else ""


def is_version_name(value: str) -> bool:
    parts = value.split(".")
    return len(parts) == 3 and all(part.isdigit() for part in parts)


def assistant_tool(
    command: str,
    *,
    include_agy: bool = False,
    match_claude_version_path: bool = True,
) -> str:
    name = command_name(command)
    if include_agy and name == "agy":
        return "agy"
    if name == "codex" or name.startswith("codex-"):
        return "codex"
    if name == "claude" or name.startswith("claude-"):
        return "claude"
    if match_claude_version_path and "/claude/versions/" in command and is_version_name(name):
        return "claude"
    return ""


def words_tool(words: list[str], *, include_agy: bool = False) -> str:
    if not words:
        return ""
    name = Path(words[0]).name
    if include_agy and name == "agy":
        return "agy"
    if name == "codex" or name.startswith("codex-"):
        return "codex"
    if name == "claude" or name.startswith("claude-"):
        return "claude"
    if is_version_name(name) and "/claude/versions/" in words[0]:
        return "claude"
    return ""


def pane_tool(
    pane: dict[str, str],
    *,
    include_agy: bool = False,
    match_claude_version_path: bool = True,
) -> str:
    command = pane.get("command", "")
    tool = assistant_tool(
        command,
        include_agy=include_agy,
        match_claude_version_path=match_claude_version_path,
    )
    if tool:
        return tool
    title = pane.get("title", "")
    if is_version_name(command) and (
        title.startswith("✳ ") or title.startswith(SPINNER_PREFIXES)
    ):
        return "claude"
    return ""


def realpath(value: str) -> str:
    return os.path.realpath(os.path.expanduser(value)) if value else ""


def load_json(path: Path) -> dict[str, object]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def parse_epoch(value: object) -> Optional[float]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        epoch = float(value)
        if not math.isfinite(epoch):
            return None
        for _ in range(3):
            if epoch <= 10_000_000_000:
                break
            epoch /= 1000.0
        return epoch if 0 < epoch <= 10_000_000_000 else None
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        return parse_epoch(float(text))
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def state_completed_epoch(state: dict[str, object]) -> Optional[float]:
    for key in ("completed_at_ns", "completed_at"):
        epoch = parse_epoch(state.get(key))
        if epoch is not None:
            return epoch
    return None


def state_root(
    tool: str,
    *,
    state_dir: Path = STATE_DIR,
    claude_state_dir: Path = CLAUDE_STATE_DIR,
) -> Path:
    return claude_state_dir if tool == "claude" else state_dir


def state_path_for_pane(
    pane_id: str,
    tool: str,
    tmux_socket: str = "",
    *,
    state_dir: Path = STATE_DIR,
    claude_state_dir: Path = CLAUDE_STATE_DIR,
) -> Path:
    root = state_root(tool, state_dir=state_dir, claude_state_dir=claude_state_dir)
    namespaced = server_state_dir(root, tmux_socket)
    if namespaced is not None:
        root = namespaced
    return root / f"pane-{pane_id.lstrip('%')}.json"


def state_path_candidates(
    pane: dict[str, str],
    tool: str,
    *,
    state_dir: Path = STATE_DIR,
    claude_state_dir: Path = CLAUDE_STATE_DIR,
) -> list[tuple[Path, Path, bool]]:
    roots = [state_root(tool, state_dir=state_dir, claude_state_dir=claude_state_dir)]
    if tool == "claude":
        roots.append(state_dir)
    namespaced = [
        (
            state_path_for_pane(
                pane["pane_id"],
                "claude" if root == claude_state_dir else "codex",
                pane["socket_path"],
                state_dir=state_dir,
                claude_state_dir=claude_state_dir,
            ),
            root,
            False,
        )
        for root in roots
    ]
    if any(path.exists() for path, _root, _legacy in namespaced):
        return namespaced
    return namespaced + [
        (root / f"pane-{pane['pane_id'].lstrip('%')}.json", root, True)
        for root in roots
    ]


def ambiguous_legacy_state(
    root: Path, state: dict[str, object], tmux_socket: str
) -> bool:
    del root, tmux_socket
    # Socketless legacy state is ambiguous across tmux servers even when a
    # custom socket happens to be named "default".
    return not str(state.get("tmux_socket", state.get("socket_path", ""))).strip()


def state_resume_id(state: dict[str, object], tool: str) -> str:
    key = "session_id" if tool == "claude" else "thread_id"
    value = state.get(key)
    return str(value).strip() if is_uuid(value) else ""


def state_matches_pane(
    state: dict[str, object],
    tool: str,
    pane: dict[str, str],
    process_start_epoch: Optional[float],
    *,
    saved_dir: Optional[str] = None,
) -> bool:
    if process_start_epoch is None:
        return False
    if str(state.get("pane_id", "")).strip() != pane["pane_id"]:
        return False
    if str(state.get("window_id", "")).strip() != pane["window_id"]:
        return False

    state_cwd = str(state.get("cwd", "")).strip()
    if not state_cwd:
        return False
    if saved_dir is not None:
        if not saved_dir or realpath(state_cwd) != realpath(saved_dir):
            return False
        if pane.get("path") and realpath(state_cwd) != realpath(pane["path"]):
            return False
    else:
        if not pane.get("path") or realpath(state_cwd) != realpath(pane["path"]):
            return False

    state_tool = str(state.get("tool", "")).strip()
    state_source = str(state.get("source", "")).strip()
    if state_tool and state_tool != tool:
        return False
    if state_source and state_source != tool:
        return False

    state_socket = str(state.get("tmux_socket", state.get("socket_path", ""))).strip()
    pane_socket = pane.get("socket_path", "").strip()
    if not pane_socket:
        return False
    if state_socket and realpath(state_socket) != realpath(pane_socket):
        return False

    completed_epoch = state_completed_epoch(state)
    return (
        completed_epoch is not None
        and completed_epoch >= process_start_epoch + PROCESS_START_GRANULARITY_SECONDS
    )


def process_lstart_epoch(pid: str) -> Optional[float]:
    if not pid.isdigit():
        return None
    try:
        text = subprocess.check_output(
            ["ps", "-p", pid, "-o", "lstart="],
            text=True,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": "C"},
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    try:
        return datetime.strptime(text, "%a %b %d %H:%M:%S %Y").timestamp()
    except ValueError:
        return None


def process_rows() -> list[tuple[str, str, str]]:
    try:
        output = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,command="],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return []

    rows: list[tuple[str, str, str]] = []
    for line in output.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3:
            rows.append((parts[0], parts[1], parts[2]))
    return rows


def children_by_parent(
    rows: list[tuple[str, str, str]],
) -> dict[str, list[tuple[str, str]]]:
    children: dict[str, list[tuple[str, str]]] = {}
    for pid, ppid, command in rows:
        children.setdefault(ppid, []).append((pid, command))
    return children


def _darwin_process_argv(pid: int) -> list[str]:
    library_name = ctypes.util.find_library("c")
    if not library_name:
        return []
    try:
        libc = ctypes.CDLL(library_name, use_errno=True)
        mib = (ctypes.c_int * 3)(1, 49, pid)  # CTL_KERN, KERN_PROCARGS2, pid
        size = ctypes.c_size_t(0)
        if (
            libc.sysctl(mib, 3, None, ctypes.byref(size), None, 0) != 0
            or size.value <= 4
        ):
            return []
        buffer = ctypes.create_string_buffer(size.value)
        if libc.sysctl(mib, 3, buffer, ctypes.byref(size), None, 0) != 0:
            return []
    except (AttributeError, OSError, ValueError):
        return []

    raw = buffer.raw[: size.value]
    argc = int.from_bytes(raw[:4], byteorder=sys.byteorder, signed=True)
    if argc <= 0 or argc > 100_000:
        return []
    offset = raw.find(b"\0", 4)
    if offset < 0:
        return []
    offset += 1
    while offset < len(raw) and raw[offset] == 0:
        offset += 1

    argv: list[str] = []
    for _ in range(argc):
        end = raw.find(b"\0", offset)
        if end < 0:
            return []
        argv.append(raw[offset:end].decode("utf-8", errors="surrogateescape"))
        offset = end + 1
    return argv


def process_argv(pid: str) -> list[str]:
    if not pid.isdigit():
        return []
    proc_path = Path(f"/proc/{pid}/cmdline")
    try:
        if proc_path.is_file():
            raw = proc_path.read_bytes()
            return [
                part.decode("utf-8", errors="surrogateescape")
                for part in raw.split(b"\0")
                if part
            ]
    except OSError:
        return []
    if sys.platform == "darwin":
        return _darwin_process_argv(int(pid))
    return []


def find_assistant_process(
    pane: dict[str, str],
    tool: str,
    children: dict[str, list[tuple[str, str]]],
    *,
    argv_fn: Callable[[str], list[str]] = process_argv,
    words_tool_fn: Callable[[list[str]], str] = words_tool,
    lossy_tool_fn: Callable[[str], str] = assistant_tool,
) -> tuple[str, list[str]]:
    candidates: list[tuple[str, list[str]]] = []

    root_words = argv_fn(pane["pane_pid"])
    if words_tool_fn(root_words) == tool:
        candidates.append((pane["pane_pid"], root_words))

    for pid, lossy_command in children.get(pane["pane_pid"], []):
        exact_words = argv_fn(pid)
        if words_tool_fn(exact_words) == tool:
            candidates.append((pid, exact_words))
            continue
        lossy_name = command_name(lossy_command)
        if not exact_words and (
            lossy_tool_fn(lossy_command) == tool
            or (tool == "claude" and is_version_name(lossy_name))
        ):
            # An apparent assistant whose argv cannot be read prevents proving
            # that the remaining exact candidate is unique.
            return "", []

    return candidates[0] if len(candidates) == 1 else ("", [])
