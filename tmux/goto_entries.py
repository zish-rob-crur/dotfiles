#!/usr/bin/env python3
"""Entries for fzf-goto.sh (prefix+g / prefix+w): the current session as a tree.

One line per window (index, assistant state, name, directory) followed by its
panes worth telling apart: assistants, editors and anything with a title. Plain
idle shells are reached through their window. A window with one such pane
carries that pane's text on its own line. A pane's text is its session title or
cleaned pane title, so typing a topic finds the pane working on it.

Each output line is tab-separated for the shell script:
    type id display state window_id pane_id target_session target_client target_tty window_index pane_index
with "-" for empty fields (bash `read` collapses empty tab-separated fields).
state is CURRENT, VISIBLE (shown by another Ghostty client of the same session
group; the target_* fields name that client) or NORMAL.
Actionable windows come first; pins and visibility break ties within each state.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tmux_panes import clean_command, clean_title, tmux  # noqa: E402

FS = "\x1f"
DIM, RESET, CYAN, BOLD, NOBOLD = "\033[2m", "\033[0m", "\033[36m", "\033[1m", "\033[22m"
# Pane text sits well below the bold window names. A fixed grey, not dim: the
# popup dims unmatched lines, and dim on dim would hide which panes matched.
# fzf-goto.sh passes the macOS appearance in GOTO_THEME.
MUTED = "\033[38;2;75;83;93m" if os.environ.get("GOTO_THEME") == "light" else "\033[38;2;166;176;160m"
SHELLS = {"zsh", "bash", "fish", "sh"}
STATE_GLYPHS = (("●", "\033[34m●"), ("◆", "\033[33m◆"), ("󰄬", "\033[32m✓"), ("×", "\033[31m×"))


def rows(args: list[str], width: int) -> list[list[str]]:
    return [parts for line in tmux(args).splitlines() if len(parts := line.split(FS)) == width]


def glyph(badge: str) -> str:
    return "".join(f"{shown}{RESET}" for raw, shown in STATE_GLYPHS if raw in badge) or " "


SYMBOLS = {"waiting": "◆", "errored": "×", "working": "●", "done": "󰄬"}
PRIORITY = {"waiting": 0, "errored": 1, "done": 2}


def project_key(path: str) -> tuple[str, str]:
    """Worktrees share a Git common directory. Outside Git, match only the same cwd."""
    try:
        result = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=1)
        if result.returncode == 0 and result.stdout.strip():
            return "git", os.path.realpath(result.stdout.rstrip("\n"))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "cwd", os.path.realpath(path)


def attention_key(status: str) -> tuple[int, int]:
    state, _, since = status.partition(":")
    return PRIORITY.get(state, 3), int(since) if since.isdigit() else 0


def search_suffix(title: str, session_title: str, path: str, branch: str = "", keywords: str = "") -> str:
    # Search metadata is consumed by goto_search.py, never rendered in the list.
    text = " · ".join(dict.fromkeys(s for s in (session_title, title, branch, path, keywords) if s))
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    return text


def pane_text(command: str, title: str, session_title: str, path: str) -> str:
    if command in SHELLS and ("@" in title or title.endswith(path)):
        return ""
    title = clean_title(session_title or title, path)
    title = re.sub(r"(\s+-)?\s+\(.*\)\s+-\s+N?vim$|\s+-\s+N?vim$", "", title).lstrip("<")  # "file.md (~/dir) - Nvim" -> "file.md"
    return "" if title == command or title in path.split("/") else title


def visible_clients(current_client: str, session: str, group: str) -> dict[str, tuple[str, str, str]]:
    """window id -> (session, client, tty) for other Ghostty clients in the same session group."""
    seen = {}
    for client, tty, term, termtype, csession, cgroup, window_id in rows(
        ["list-clients", "-F", FS.join(["#{client_name}", "#{client_tty}", "#{client_termname}", "#{client_termtype}",
                                        "#{session_name}", "#{session_group}", "#{window_id}"])], 7):
        same_group = cgroup == group if cgroup else csession == session
        if client != current_client and same_group and "ghostty" in f"{term} {termtype}".lower():
            seen.setdefault(window_id, (csession, client, tty))
    return seen


def window_sort_key(row: list[str], visible: dict, current: str) -> tuple:
    """Actionable work first; pins break ties rather than promote completed work."""
    wid, index, _name, badge, _pane, _path, pin = row
    if '×' in badge or '◆' in badge:
        priority = 0
    elif '●' in badge:
        priority = 1
    elif '󰄬' in badge or '✓' in badge:
        priority = 3
    else:
        priority = 2
    return (priority, pin != '1', not (wid in visible and wid != current), int(index))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    for name in ("--client", "--session", "--group", "--window-id"):
        parser.add_argument(name, default="")
    parser.add_argument('--state-dir', type=Path)
    parser.add_argument('--toggle-pin')
    parser.add_argument('--scope', choices=('all', 'project', 'next', 'attention'), default='all')
    parser.add_argument('--pane', default='')
    args = parser.parse_args(argv[1:])
    if args.toggle_pin:
        from window_pin import toggle_pin
        toggle_pin(args.toggle_pin)
    group = args.group or args.session
    visible = visible_clients(args.client, args.session, group)
    pane_rows = rows(["list-panes", "-s", "-t", args.session, "-F", FS.join(
        ["#{window_id}", "#{pane_id}", "#{pane_index}", "#{pane_current_command}", "#{pane_title}",
         "#{?#{@codex-session-title},#{@codex-session-title},#{@agy-session-title}}", "#{pane_current_path}", "#{@agent-status}"])], 8)
    if args.scope == "project":
        origin = next((r[6] for r in pane_rows if r[1] == args.pane), None)
        if not origin:
            return 0
        from concurrent.futures import ThreadPoolExecutor
        paths = list(dict.fromkeys(r[6] for r in pane_rows))
        with ThreadPoolExecutor(max_workers=6) as pool:
            projects = dict(zip(paths, pool.map(project_key, paths)))
        pane_rows = [r for r in pane_rows if projects[r[6]] == projects[origin]]
    if args.scope in ("attention", "next"):
        pane_rows = [r for r in pane_rows if attention_key(r[7])[0] < 3
                     and (args.scope != "next" or r[1] != args.pane)]
        pane_rows.sort(key=lambda r: attention_key(r[7]))
        if not pane_rows:
            return 0
    panes: dict[str, list[list[str]]] = {}
    statuses = {}
    for wid, *row, status in pane_rows:
        panes.setdefault(wid, []).append(row)
        statuses[row[0]] = status.partition(":")[0]

    out = []
    pane_entries = []

    def emit(kind, id_, display, window_id, pane_id, window_index, pane_index, search="", kw="", meta="", output=out):
        if window_id == args.window_id:
            state, target = "CURRENT", (args.session, args.client, "")
        elif window_id in visible:
            state, target = "VISIBLE", visible[window_id]
        else:
            state, target = "NORMAL", (args.session, args.client, "")
        fields = [kind, id_, display, state, window_id, pane_id, *target, window_index, pane_index, search, kw or "(none)", meta or path]
        output.append("\t".join(f.replace("\t", " ") or "-" for f in fields))

    if args.scope == "next":
        wid, pid, pindex, cmd, _, _, path, _ = pane_rows[0]
        emit("P", pid, cmd, wid, pid, "", pindex, path)
        print(out[0])
        return 0

    windows = rows(["list-windows", "-t", args.session, "-F", FS.join(
        ["#{window_id}", "#{window_index}", "#{window_name}", "#{@codex-badge}", "#{pane_id}", "#{pane_current_path}", "#{@focus-pin}"])], 7)
    windows.sort(key=lambda row: window_sort_key(row, visible, args.window_id))
    if args.scope == "attention":
        order = {wid: i for i, wid in enumerate(panes)}
        windows.sort(key=lambda row: order.get(row[0], len(order)))
    metadata = {}
    for window_id, index, name, badge, active_pane, path, pin in windows:
        group_panes = panes.get(window_id, [])
        if not group_panes:
            continue
        if args.scope != "all":
            if args.scope == "attention" or not any(p[0] == active_pane for p in group_panes):
                active_pane, *_, path = group_panes[0]
            badge = "".join(SYMBOLS.get(statuses[p[0]], "") for p in group_panes)
        metadata[window_id] = {
            "pinned": pin == "1",
            "working": [p[0] for p in group_panes if statuses[p[0]] == "working"],
            "completed": [p[0] for p in group_panes if statuses[p[0]] == "done"],
        }
        mark = "*" if window_id == args.window_id else " "
        where = f"  {CYAN}⧉ {visible[window_id][2] or visible[window_id][1]}{RESET}" if window_id in visible else ""
        directory = os.path.basename(path)
        head = f"{'󰐃 ' if pin == '1' else '  '}{index:>2}{mark} {glyph(badge)} {BOLD}{name}{NOBOLD}  {DIM}{directory}{RESET}{where}"
        members = []
        for pid, pindex, cmd, title, stitle, ppath in group_panes:
            cmd = clean_command(cmd)
            text = pane_text(cmd, title, stitle, ppath)
            if args.state_dir:
                emit("P", pid, f"{pid}  {index}.{pindex}  {name}  {cmd}", window_id, pid, index, pindex,
                     ppath, "", ppath, output=pane_entries)
            if text or cmd not in SHELLS or args.scope == "project" or statuses[pid]:
                search = search_suffix(title, stitle, ppath)
                members.append((pid, pindex, cmd, ppath, text, search, search))
        wmeta = search_suffix("", "", path)
        if len(members) <= 1:
            text = f"  {MUTED}{members[0][4]}{RESET}" if members else ""
            emit("W", window_id, f"{head}{text}".rstrip(), window_id, members[0][0] if members else active_pane, index, "",
                 members[0][5] if members else path, "", members[0][6] if members else wmeta)
            continue
        emit("W", window_id, head, window_id, active_pane, index, "", wmeta, "", wmeta)
        for n, (pid, pindex, cmd, ppath, text, search, meta) in enumerate(members):
            branch = "└" if n == len(members) - 1 else "├"
            symbol = glyph(SYMBOLS.get(statuses[pid], ""))
            elsewhere = f"  {DIM}{os.path.basename(ppath)}{RESET}" if ppath != path else ""
            emit("P", pid, f"     {DIM}{branch}{RESET} {symbol} {MUTED}{cmd:<7} {text}{RESET}{elsewhere}".rstrip(),
                 window_id, pid, index, pindex, search, "", meta)
    if args.state_dir:
        (args.state_dir / "window-meta.json").write_text(json.dumps(metadata, ensure_ascii=False))
        (args.state_dir / "pane-entries").write_text("\n".join(pane_entries))
        (args.state_dir / "entries").write_text("\n".join(out) + "\n")
        window_rows = [(i, row.split('\t')) for i, row in enumerate(out, 1) if row.startswith('W\t')]
        (args.state_dir / 'windows').write_text(''.join(f'{fields[9]}\t{i}\n' for i, fields in window_rows))
        start = next((i for i, fields in window_rows if fields[4] == args.window_id), 1)
        (args.state_dir / 'start').write_text(str(start))
    if out:
        print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
