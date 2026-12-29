#!/usr/bin/env python3

from __future__ import annotations

import argparse
import fcntl
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from assistant_completion_state import server_state_dir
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
    realpath,
    shell_words as command_words,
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


def tmux(args: list[str], check: bool = True) -> str:
    result = subprocess.run(
        ["tmux", *args],
        check=check,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return result.stdout.rstrip("\n")


def command_tool(command: str) -> str:
    return _assistant_tool(
        command, include_agy=False, match_claude_version_path=False
    )


def pane_tool(pane: dict[str, str]) -> str:
    return _pane_tool(
        pane, include_agy=False, match_claude_version_path=False
    )


def words_tool(words: list[str]) -> str:
    return _words_tool(words, include_agy=False)


def state_root(tool: str) -> Path:
    return _state_root(tool, state_dir=STATE_DIR, claude_state_dir=CLAUDE_STATE_DIR)


def state_path(pane_id: str, tool: str, tmux_socket: str = "") -> Path:
    return _state_path_for_pane(
        pane_id, tool, tmux_socket, state_dir=STATE_DIR, claude_state_dir=CLAUDE_STATE_DIR
    )


def state_path_candidates(pane: dict[str, str], tool: str) -> list[tuple[Path, bool]]:
    return [
        (path, legacy)
        for path, _root, legacy in _state_path_candidates(
            pane, tool, state_dir=STATE_DIR, claude_state_dir=CLAUDE_STATE_DIR
        )
    ]


def usable_dir(value: str) -> str:
    path = Path(value).expanduser() if value else Path.home()
    return str(path) if path.is_dir() else str(Path.home())


def state_matches_pane(
    state: dict[str, object],
    pane: dict[str, str],
    tool: str,
    process_start_epoch: Optional[float],
) -> bool:
    return _state_matches_pane(state, tool, pane, process_start_epoch)


def exited_assistant_session(
    pane: dict[str, str],
    children: dict[str, list[tuple[str, str]]],
    tool_filter: str,
) -> tuple[str, str, str]:
    if pane["command"] not in {"zsh", "bash"} or children.get(pane["pane_pid"]):
        return "", "", ""
    tail = tmux(["capture-pane", "-p", "-S", "-15", "-t", pane["pane_id"]], check=False)
    for candidate in ("codex", "claude"):
        if tool_filter not in {"all", candidate}:
            continue
        if f"[{candidate} exited with status " not in tail:
            continue
        for path, legacy in state_path_candidates(pane, candidate):
            state = load_json(path)
            if legacy and ambiguous_legacy_state(path.parent, state, pane["socket_path"]):
                continue
            if str(state.get("pane_id", "")).strip() != pane["pane_id"]:
                continue
            if str(state.get("window_id", "")).strip() != pane["window_id"]:
                continue
            state_cwd = str(state.get("cwd", "")).strip()
            if not state_cwd or not pane["path"] or realpath(state_cwd) != realpath(pane["path"]):
                continue
            state_socket = str(state.get("tmux_socket", state.get("socket_path", ""))).strip()
            if not pane.get("socket_path") or (
                state_socket and realpath(state_socket) != realpath(pane["socket_path"])
            ):
                continue
            session_id = state_resume_id(state, candidate)
            if session_id:
                return candidate, session_id, state_cwd
    return "", "", ""


def saved_session_id(
    tool: str,
    pane: dict[str, str],
    process_start_epoch: Optional[float],
) -> tuple[str, str]:
    for path, legacy in state_path_candidates(pane, tool):
        state = load_json(path)
        if legacy and ambiguous_legacy_state(path.parent, state, pane["socket_path"]):
            continue
        if not state_matches_pane(state, pane, tool, process_start_epoch):
            continue
        if tool == "claude" and (
            path.parent == STATE_DIR or path.parent.parent.parent == STATE_DIR
        ):
            if str(state.get("source", "")).strip() != "claude":
                continue
        session_id = state_resume_id(state, tool)
        if session_id:
            return session_id, str(state.get("cwd", "")).strip()
    return "", ""


def current_assistant_process(
    pane: dict[str, str],
    tool: str,
    children: dict[str, list[tuple[str, str]]],
) -> tuple[str, list[str]]:
    # More than one direct assistant child means at least one can be a
    # background/stopped job. tmux's pane command cannot identify which child
    # owns the foreground terminal reliably enough for destructive respawn.
    return find_assistant_process(
        pane,
        tool,
        children,
        argv_fn=process_argv,
        words_tool_fn=words_tool,
        lossy_tool_fn=command_tool,
    )


def source_words(tool: str, exact_words: list[str]) -> list[str]:
    if exact_words and words_tool(exact_words) == tool:
        return exact_words
    return [tool]


def list_panes() -> list[dict[str, str]]:
    fmt = "\t".join(
        [
            "#{pane_id}",
            "#{pane_pid}",
            "#{pane_current_command}",
            "#{pane_title}",
            "#{pane_current_path}",
            "#{session_name}",
            "#{window_id}",
            "#{window_index}",
            "#{pane_index}",
            "#{window_name}",
            "#{socket_path}",
            "#{pid}",
        ]
    )
    output = tmux(["list-panes", "-a", "-F", fmt], check=True)
    panes: list[dict[str, str]] = []
    seen: set[str] = set()
    for line in output.splitlines():
        parts = line.split("\t", 11)
        if len(parts) != 12:
            continue
        (
            pane_id,
            pane_pid,
            command,
            title,
            path,
            session_name,
            window_id,
            window_index,
            pane_index,
            window_name,
            socket_path,
            server_pid,
        ) = parts
        if not pane_id or pane_id in seen or not server_pid.isdigit():
            continue
        seen.add(pane_id)
        panes.append(
            {
                "pane_id": pane_id,
                "pane_pid": pane_pid,
                "command": command,
                "title": title,
                "path": path,
                "session_name": session_name,
                "window_id": window_id,
                "window_index": window_index,
                "pane_index": pane_index,
                "window_name": window_name,
                "socket_path": socket_path,
                "server_pid": server_pid,
            }
        )
    return panes


def live_pane_identity(pane_id: str) -> dict[str, str]:
    fmt = "\t".join(
        (
            "#{pane_id}",
            "#{pane_pid}",
            "#{pane_current_command}",
            "#{pane_title}",
            "#{socket_path}",
            "#{pid}",
        )
    )
    try:
        fields = tmux(["display-message", "-p", "-t", pane_id, fmt], check=True).split(
            "\t", 5
        )
    except (OSError, subprocess.CalledProcessError):
        return {}
    if (
        len(fields) != 6
        or fields[0] != pane_id
        or not fields[1].isdigit()
        or not fields[5].isdigit()
    ):
        return {}
    return dict(
        zip(
            (
                "pane_id",
                "pane_pid",
                "command",
                "title",
                "socket_path",
                "server_pid",
            ),
            fields,
        )
    )


def process_identity_matches(
    pane: dict[str, str],
    tool: str,
    process_pid: str,
    process_start_epoch: float,
    exact_words: list[str],
) -> bool:
    live_pane = live_pane_identity(pane["pane_id"])
    if not live_pane or live_pane["pane_pid"] != pane["pane_pid"]:
        return False
    if live_pane["server_pid"] != pane.get("server_pid", ""):
        return False
    if realpath(live_pane.get("socket_path", "")) != realpath(
        pane.get("socket_path", "")
    ):
        return False
    live_children = children_by_parent(process_rows())
    if live_pane["command"] in {"zsh", "bash"} and process_pid == pane["pane_pid"]:
        if live_children.get(live_pane["pane_pid"]) or process_argv(process_pid) != exact_words:
            return False
        return process_lstart_epoch(process_pid) == process_start_epoch
    if pane_tool(live_pane) != tool:
        return False
    live_pid, live_words = current_assistant_process(live_pane, tool, live_children)
    if (
        live_pid != process_pid
        or live_words != exact_words
        or words_tool(live_words) != tool
    ):
        return False
    return process_lstart_epoch(live_pid) == process_start_epoch


def respawn_lock_path(pane: dict[str, str]) -> Path:
    server_pid = pane.get("server_pid", "")
    pane_number = pane.get("pane_id", "").lstrip("%")
    namespaced = server_state_dir(STATE_DIR, pane.get("socket_path", ""))
    if namespaced is None or not server_pid.isdigit() or not pane_number.isdigit():
        raise OSError("invalid tmux respawn lock identity")
    return (
        namespaced
        / "restart-locks"
        / f"server-{server_pid}"
        / f"pane-{pane_number}.lock"
    )


@contextmanager
def pane_respawn_lock(pane: dict[str, str]) -> Iterator[None]:
    lock_path = respawn_lock_path(pane)
    for directory in (
        STATE_DIR,
        STATE_DIR / "servers",
        lock_path.parent.parent.parent,
        lock_path.parent.parent,
        lock_path.parent,
    ):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(directory, 0o700)

    descriptor = os.open(
        str(lock_path),
        os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def verified_respawn(
    pane: dict[str, str],
    tool: str,
    process_pid: str,
    process_start_epoch: float,
    exact_words: list[str],
    cwd: str,
    command: str,
) -> str:
    try:
        with pane_respawn_lock(pane):
            if not process_identity_matches(
                pane, tool, process_pid, process_start_epoch, exact_words
            ):
                return "process changed before respawn"
            try:
                tmux(
                    [
                        "respawn-pane",
                        "-k",
                        "-t",
                        pane["pane_id"],
                        "-c",
                        usable_dir(cwd),
                        command,
                    ]
                )
            except subprocess.CalledProcessError:
                return "respawn failed"
    except OSError:
        return "respawn lock unavailable"
    return ""


def restart_panes(dry_run: bool, tool_filter: str) -> tuple[int, int, int]:
    children = children_by_parent(process_rows())
    restarted = 0
    skipped = 0
    found = 0
    interval = start_interval()
    last_started = None

    for pane in list_panes():
        tool = pane_tool(pane)
        recovered_session_id = ""
        recovered_cwd = ""
        if not tool:
            tool, recovered_session_id, recovered_cwd = exited_assistant_session(
                pane, children, tool_filter
            )
        if not tool or (tool_filter != "all" and tool != tool_filter):
            continue

        found += 1
        if recovered_session_id:
            process_pid = pane["pane_pid"]
            exact_words = process_argv(process_pid)
        else:
            process_pid, exact_words = current_assistant_process(pane, tool, children)
        if not process_pid:
            skipped += 1
            print(
                f"skip {pane['pane_id']} {tool}: foreground assistant process is ambiguous",
                file=sys.stderr,
            )
            continue

        process_start = process_lstart_epoch(process_pid)
        if not exact_words or process_start is None:
            skipped += 1
            print(
                f"skip {pane['pane_id']} {tool}: exact process identity is unavailable",
                file=sys.stderr,
            )
            continue

        if recovered_session_id:
            session_id = recovered_session_id
            cwd = recovered_cwd or pane["path"]
            source = "exited pane state"
        else:
            session_id = resume_id_from_words(exact_words, tool) if exact_words else ""
            cwd = pane["path"]
            source = "current command"
            if not session_id:
                session_id, state_cwd = saved_session_id(tool, pane, process_start)
                cwd = state_cwd or cwd
                source = "fresh pane state"

        if not session_id:
            skipped += 1
            print(
                f"skip {pane['pane_id']} {tool}: no verified current/fresh resume id",
                file=sys.stderr,
            )
            continue

        words = build_resume_words(source_words(tool, exact_words), tool, session_id)
        resolved_executable = resolve_executable(
            words[0] if words else "", cwd, tool
        )
        if not words or not resolved_executable:
            skipped += 1
            print(f"skip {pane['pane_id']} {tool}: executable is unavailable", file=sys.stderr)
            continue
        words[0] = resolved_executable
        try:
            command = shell_command(words, cwd, tool)
        except RuntimeError as error:
            skipped += 1
            print(f"skip {pane['pane_id']} {tool}: {error}", file=sys.stderr)
            continue

        label = f"{pane['session_name']}:{pane['window_index']}.{pane['pane_index']} {tool}"
        if dry_run:
            print(f"would restart {label} ({pane['pane_id']}; id from {source})")
            continue

        if last_started is not None:
            remaining = interval - (time.monotonic() - last_started)
            if remaining > 0:
                time.sleep(remaining)
        # Revalidate the process after waiting, immediately before killing it.
        respawn_error = verified_respawn(
            pane,
            tool,
            process_pid,
            process_start,
            exact_words,
            cwd,
            command,
        )
        if respawn_error:
            skipped += 1
            print(
                f"skip {pane['pane_id']} {tool}: {respawn_error}",
                file=sys.stderr,
            )
            continue

        last_started = time.monotonic()
        restarted += 1
        print(f"restarted {label} ({pane['pane_id']}; id from {source})")

    if not dry_run:
        refresh = Path.home() / "GitHubRepos/dotfiles/tmux/codex-window-badges-refresh.sh"
        if refresh.exists():
            subprocess.run(
                [str(refresh), "--force"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    return found, restarted, skipped


def display_message(message: str) -> None:
    subprocess.run(
        ["tmux", "display-message", message],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Restart Codex and Claude Code panes with verified resume IDs.")
    parser.add_argument("--dry-run", action="store_true", help="show what would restart without touching panes")
    parser.add_argument("--tool", choices=["all", "codex", "claude"], default="all")
    args = parser.parse_args()

    try:
        found, restarted, skipped = restart_panes(args.dry_run, args.tool)
    except subprocess.CalledProcessError:
        message = "No tmux server found"
        if not args.dry_run:
            display_message(message)
        print(message, file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"found={found} skipped={skipped}")
        return 0

    if found == 0:
        message = "No Codex/Claude panes found"
    elif restarted == 0:
        message = f"No Codex/Claude panes restarted ({skipped} skipped; no verified ID or respawn failed)"
    else:
        message = f"Restarted {restarted} Codex/Claude pane(s)"
        if skipped:
            message += f"; skipped {skipped}"

    display_message(message)
    print(message)
    return 0 if restarted or found == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
