#!/usr/bin/env python3

from __future__ import annotations

import os
import shlex
import stat
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional

from assistant_process import (
    CLAUDE_STATE_DIR,
    PROCESS_START_GRANULARITY_SECONDS,
    SPINNER_PREFIXES,
    STATE_DIR,
    _darwin_process_argv,
    ambiguous_legacy_state,
    assistant_tool as _assistant_tool,
    children_by_parent,
    command_name,
    find_assistant_process,
    is_version_name,
    load_json,
    pane_tool as _pane_tool,
    parse_epoch,
    process_argv,
    process_lstart_epoch,
    process_rows,
    shell_words,
    state_completed_epoch,
    state_matches_pane as _state_matches_pane,
    state_path_candidates as _state_path_candidates,
    state_path_for_pane as _state_path_for_pane,
    state_resume_id,
    state_root as _state_root,
    words_tool as _words_tool,
)
from assistant_startup import shell_command, start_interval
from assistant_restore_args import (
    build_resume_words,
    is_uuid,
    resolve_executable,
    resume_id_from_words,
)


def tmux(args: list[str]) -> str:
    return subprocess.check_output(["tmux", *args], text=True, stderr=subprocess.DEVNULL).rstrip("\n")


def assistant_tool(command: str) -> str:
    return _assistant_tool(command, include_agy=True)


def pane_tool(pane: dict[str, str]) -> str:
    return _pane_tool(pane, include_agy=True)


def words_tool(words: list[str]) -> str:
    return _words_tool(words, include_agy=True)


def state_root(tool: str) -> Path:
    return _state_root(tool, state_dir=STATE_DIR, claude_state_dir=CLAUDE_STATE_DIR)


def state_path_for_pane(pane_id: str, tool: str, tmux_socket: str = "") -> Path:
    return _state_path_for_pane(
        pane_id, tool, tmux_socket, state_dir=STATE_DIR, claude_state_dir=CLAUDE_STATE_DIR
    )


def state_path_candidates(pane: dict[str, str], tool: str) -> list[tuple[Path, Path, bool]]:
    return _state_path_candidates(
        pane, tool, state_dir=STATE_DIR, claude_state_dir=CLAUDE_STATE_DIR
    )


def current_assistant_process(
    pane: dict[str, str],
    tool: str,
    children: dict[str, list[tuple[str, str]]],
) -> tuple[str, list[str]]:
    if pane_tool(pane) != tool:
        return "", []
    return find_assistant_process(
        pane,
        tool,
        children,
        argv_fn=process_argv,
        words_tool_fn=words_tool,
        lossy_tool_fn=assistant_tool,
    )


def direct_assistant_child_start_epoch(pane_pid: str, tool: str) -> Optional[float]:
    try:
        output = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,command="],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return None

    matching_pids: list[str] = []
    for line in output.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) != 3:
            continue
        pid, ppid, command = parts
        name = command_name(command)
        matches = assistant_tool(command) == tool or (
            tool == "claude" and is_version_name(name)
        )
        if ppid == pane_pid and matches:
            matching_pids.append(pid)
    if len(matching_pids) != 1:
        return None
    return process_lstart_epoch(matching_pids[0])


def unescape_saved_dir(value: str) -> str:
    return value[1:].replace("\\ ", " ") if value.startswith(":") else ""


def valid_pane_parts(parts: list[str]) -> bool:
    return (
        len(parts) >= 11
        and parts[0] == "pane"
        and bool(parts[1])
        and parts[2].isdigit()
        and parts[5].isdigit()
        and parts[7].startswith(":")
        and parts[8] in {"0", "1"}
        and parts[10].startswith(":")
    )


def tmux_target(session_name: str, window_number: str, pane_index: str) -> str:
    return f"{session_name}:{window_number}.{pane_index}"


def pane_info_for_target(target: str) -> dict[str, str]:
    fields = tmux(
        [
            "display-message",
            "-p",
            "-t",
            target,
            (
                "#{pane_id}\t#{pane_pid}\t#{window_id}\t#{pane_current_path}"
                "\t#{socket_path}\t#{pane_current_command}\t#{pane_title}"
            ),
        ]
    ).split("\t", 6)
    if len(fields) != 7 or not fields[0] or not fields[1].isdigit() or not fields[2]:
        return {}
    return dict(
        zip(
            (
                "pane_id",
                "pane_pid",
                "window_id",
                "path",
                "socket_path",
                "command",
                "title",
            ),
            fields,
        )
    )


def state_matches_pane(
    state: dict[str, object],
    tool: str,
    pane: dict[str, str],
    saved_dir: str,
    process_start_epoch: Optional[float],
) -> bool:
    return _state_matches_pane(
        state, tool, pane, process_start_epoch, saved_dir=saved_dir
    )


def matching_state(
    pane: dict[str, str], tool: str, saved_dir: str, process_start_epoch: Optional[float]
) -> tuple[dict[str, object], str]:
    for path, root, legacy in state_path_candidates(pane, tool):
        state = load_json(path)
        if legacy and ambiguous_legacy_state(root, state, pane["socket_path"]):
            continue
        if root == STATE_DIR and tool == "claude":
            if str(state.get("source", "")).strip() != "claude":
                continue
        if not state_matches_pane(state, tool, pane, saved_dir, process_start_epoch):
            continue
        session_id = state_resume_id(state, tool)
        if session_id:
            return state, session_id
    return {}, ""


def fallback_shell_command() -> str:
    shell = os.environ.get("SHELL", "")
    if not shell or not Path(shell).is_file():
        shell = next(
            (
                path
                for path in ("/bin/zsh", "/bin/bash", "/bin/sh")
                if Path(path).is_file()
            ),
            "/bin/sh",
        )
    return f"exec {shlex.quote(shell)} -l"


@lru_cache(maxsize=1)
def agy_live_conversations() -> dict[str, set[str]]:
    # A pane option may outlive the process that set it. agy keeps its active
    # conversation's brain directory open, including after an in-app switch.
    root = str(Path.home() / ".gemini/antigravity-cli/brain") + "/"
    found: dict[str, set[str]] = {}
    try:
        scan = subprocess.run(["lsof", "-nP", "-c", "/^agy$/", "-Fpn"],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return found
    pid = ""
    for line in scan.stdout.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif pid and line.startswith("n" + root):
            ident = line[1 + len(root):].split("/", 1)[0]
            if is_uuid(ident):
                found.setdefault(pid, set()).add(ident)
    return found


def agy_restore_command(pane, children, delay):
    if pane.get("command") != "agy":
        return fallback_shell_command()
    pid, words = current_assistant_process(pane, "agy", children)
    ids = agy_live_conversations().get(pid, set())
    if not ids:
        return fallback_shell_command()
    ident = tmux(["show-options", "-pqv", "-t", pane["pane_id"], "@agy-conversation"])
    if ident not in ids:
        if ident or len(ids) != 1:
            return fallback_shell_command()
        ident = next(iter(ids))
    db = Path.home() / ".gemini/antigravity-cli/conversations" / (ident + ".db")
    if not db.is_file():
        return fallback_shell_command()
    # Restore startup modes, never replay an initial prompt or a subcommand.
    # Deduplicate flags so shell wrappers that prepend defaults don't grow
    # longer across repeated save/restore cycles.
    switches: list[str] = []
    values: dict[str, str] = {}
    options = iter(words[1:])
    for arg in options:
        if arg in {"--sandbox", "--dangerously-skip-permissions"}:
            if arg not in switches:
                switches.append(arg)
        elif arg.partition("=")[0] in {"--mode", "--model", "--effort"}:
            key, sep, value = arg.partition("=")
            value = value if sep else next(options, "")
            if value and not value.startswith("-"):
                values[key] = value
    args = [*switches, *(f"{key}={value}" for key, value in values.items())]
    return shell_command(["agy", *args, "--conversation=" + ident], pane["path"], "agy", delay)


def rewrite_pane_line(
    parts: list[str],
    delay: float = 0,
    children: Optional[dict[str, list[tuple[str, str]]]] = None,
) -> Optional[str]:
    if not valid_pane_parts(parts):
        return None

    updated = parts.copy()
    session_name = parts[1]
    window_number = parts[2]
    pane_index = parts[5]
    pane_title = parts[6]
    saved_dir = unescape_saved_dir(parts[7])
    pane_current_command = parts[9]
    saved_command = parts[10][1:]
    tool = pane_tool(
        {"command": pane_current_command, "title": pane_title}
    ) or assistant_tool(saved_command)
    if not tool:
        return None

    target = tmux_target(session_name, window_number, pane_index)
    try:
        pane = pane_info_for_target(target)
    except (OSError, subprocess.CalledProcessError):
        pane = {}

    if tool == "agy":
        if children is None:
            children = children_by_parent(process_rows())
        updated[10] = ":" + agy_restore_command(pane, children, delay)
        return "\t".join(updated)

    session_id = ""
    verified_words = [tool]
    if pane and pane_tool(pane) == tool:
        if children is None:
            children = children_by_parent(process_rows())
        process_pid, exact_words = current_assistant_process(pane, tool, children)
        process_start: Optional[float] = None
        if process_pid:
            process_start = process_lstart_epoch(process_pid)
            current_id = resume_id_from_words(exact_words, tool)
            if current_id:
                session_id = current_id
                verified_words = exact_words
        elif words_tool(process_argv(pane["pane_pid"])) != tool:
            # Exact argv may be unavailable on a supported platform. A fresh
            # state file may still verify one unique direct assistant child,
            # but the lossy snapshot command must not become the restore source.
            process_start = direct_assistant_child_start_epoch(pane["pane_pid"], tool)

        if not session_id and process_start is not None:
            _state, session_id = matching_state(
                pane, tool, saved_dir, process_start
            )
            if process_pid:
                verified_words = exact_words

    if session_id:
        resume_words = build_resume_words(verified_words, tool, session_id)
        executable = resolve_executable(
            resume_words[0], pane.get("path", "") or saved_dir, tool
        )
        if executable:
            resume_words[0] = executable
            canonical = shell_command(resume_words, pane.get("path", "") or saved_dir, tool, delay)
        else:
            canonical = fallback_shell_command()
    else:
        # Restoring an unverified assistant command can open a picker or start a new
        # session with stale permission flags. Restore a normal login shell instead.
        canonical = fallback_shell_command()

    if canonical == saved_command:
        return None
    updated[10] = f":{canonical}"
    return "\t".join(updated)


def atomic_write(path: Path, text: str, mode: int) -> None:
    temp_name = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            delete=False,
        ) as handle:
            temp_name = handle.name
            os.fchmod(handle.fileno(), mode)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        try:
            directory_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    finally:
        if temp_name:
            try:
                Path(temp_name).unlink()
            except FileNotFoundError:
                pass


def rewrite_file(path: Path) -> None:
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            original = handle.read()
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return

    changed = False
    rewritten: list[str] = []
    slot = 0
    interval = start_interval()
    cached_children: Optional[dict[str, list[tuple[str, str]]]] = None
    for line in original.splitlines():
        parts = line.split("\t")
        if (
            cached_children is None
            and valid_pane_parts(parts)
            and (
                pane_tool({"command": parts[9], "title": parts[6]})
                or assistant_tool(parts[10][1:])
            )
        ):
            cached_children = children_by_parent(process_rows())
        replacement = rewrite_pane_line(
            parts, delay=slot * interval, children=cached_children
        )
        if valid_pane_parts(parts) and ' -lic ' in (replacement or line).split('\t')[10]:
            slot += 1
        if replacement is None:
            rewritten.append(line)
        else:
            rewritten.append(replacement)
            changed = True

    if changed or mode != 0o600:
        if changed:
            suffix = "\n" if original.endswith("\n") else ""
            contents = "\n".join(rewritten) + suffix
        else:
            contents = original
        atomic_write(path, contents, 0o600)


def main() -> int:
    if len(sys.argv) != 2:
        return 0
    rewrite_file(Path(sys.argv[1]).expanduser())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
