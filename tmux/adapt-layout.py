#!/usr/bin/env python3
"""Adapt a tmux window's pane layout to its pane count and client aspect ratio."""

from __future__ import annotations

import json
import math
import subprocess
import sys


MIN_PANE_COLS = 60
MIN_PANE_ROWS = 10
TARGET_PANE_ASPECT = 1.35


def tmux(*args: str) -> str:
    return subprocess.check_output(["tmux", *args], text=True).strip()


def choose_grid(
    count: int,
    width: int,
    height: int,
    cell_w: int,
    cell_h: int,
) -> tuple[int, int]:
    """Choose (cols, rows) balancing pane pixel aspect ratio and minimum width."""
    cw = max(cell_w, 1)
    ch = max(cell_h, 1)
    candidates: list[tuple[int, int, float, float]] = []
    for cols in range(1, count + 1):
        rows = math.ceil(count / cols)
        if cols > 1 and math.ceil(count / (cols - 1)) == rows:
            # Fewer columns with the same row count already packs tighter.
            continue
        pane_w = (width - (cols - 1)) / cols
        pane_h = (height - (rows - 1)) / rows
        if pane_w < 2 or pane_h < 2:
            continue
        candidates.append((cols, rows, pane_w, pane_h))

    readable = [c for c in candidates if c[2] >= MIN_PANE_COLS and c[3] >= MIN_PANE_ROWS]
    pool = readable or [c for c in candidates if c[2] >= MIN_PANE_COLS] or candidates

    def score(item: tuple[int, int, float, float]) -> tuple[float, int]:
        cols, rows, pane_w, pane_h = item
        aspect = (pane_w * cw) / (pane_h * ch)
        distortion = abs(math.log(max(aspect, 1e-6) / TARGET_PANE_ASPECT))
        empty = cols * rows - count
        return (distortion + 0.08 * empty, empty)

    best_cols, best_rows, _, _ = min(pool, key=score)
    return best_cols, best_rows


def distribute(total: int, parts: int) -> list[int]:
    usable = total - (parts - 1)
    base, rem = divmod(usable, parts)
    return [base + (1 if i < rem else 0) for i in range(parts)]


def distribute_panes_across_rows(panes: list[tuple[int, str]], rows: int) -> list[list[tuple[int, str]]]:
    base, rem = divmod(len(panes), rows)
    groups: list[list[tuple[int, str]]] = []
    offset = 0
    for r in range(rows):
        size = base + (1 if r < rem else 0)
        groups.append(panes[offset : offset + size])
        offset += size
    return groups


def build_json_grid(
    panes: list[tuple[int, str]],
    width: int,
    height: int,
    rows: int,
) -> str:
    row_groups = distribute_panes_across_rows(panes, rows)
    row_heights = distribute(height, rows)

    def make_row(group: list[tuple[int, str]], y: int, rh: int) -> dict:
        if len(group) == 1:
            idx, pid = group[0]
            return {"t": "p", "w": width, "h": rh, "x": 0, "y": y, "i": idx, "I": pid}
        widths = distribute(width, len(group))
        children = []
        x = 0
        for (idx, pid), pw in zip(group, widths):
            children.append({"t": "p", "w": pw, "h": rh, "x": x, "y": y, "i": idx, "I": pid})
            x += pw + 1
        return {"t": "h", "w": width, "h": rh, "x": 0, "y": y, "c": children}

    if rows == 1:
        root = make_row(row_groups[0], 0, height)
    else:
        children = []
        y = 0
        for group, rh in zip(row_groups, row_heights):
            children.append(make_row(group, y, rh))
            y += rh + 1
        root = {"t": "v", "w": width, "h": height, "x": 0, "y": 0, "c": children}

    return json.dumps({"V": 2, "L": root}, separators=(",", ":"))


def adapt_window(
    window_id: str,
    client_w: int,
    client_h: int,
    cell_w: int,
    cell_h: int,
) -> None:
    tmux("set-option", "-wuq", "-t", window_id, "@zish_saved_layout")
    raw_panes = tmux("list-panes", "-t", window_id, "-F", "#{pane_index}\t#{pane_id}")
    panes = [(int(idx), pid) for idx, pid in (line.split("\t") for line in raw_panes.splitlines() if line)]
    count = len(panes)
    if count <= 1:
        return

    landscape = (client_w * max(cell_w, 1)) > (client_h * max(cell_h, 1))
    if count == 2:
        tmux("select-layout", "-t", window_id, "even-horizontal" if landscape else "even-vertical")
        return
    if count == 3:
        tmux("select-layout", "-t", window_id, "main-vertical" if landscape else "main-horizontal")
        return

    dims = tmux("display-message", "-p", "-t", window_id, "#{window_width}\t#{window_height}")
    win_w, win_h = (int(v) for v in dims.split("\t"))
    _, rows = choose_grid(count, win_w, win_h, cell_w, cell_h)
    layout = build_json_grid(panes, win_w, win_h, rows)
    result = subprocess.run(["tmux", "select-layout", "-t", window_id, layout], capture_output=True, text=True)
    if result.returncode != 0:
        tmux("select-layout", "-t", window_id, "tiled")


def main(argv: list[str]) -> int:
    if len(argv) != 6:
        print(f"usage: {argv[0]} WINDOW_ID CLIENT_W CLIENT_H CELL_W CELL_H", file=sys.stderr)
        return 2
    adapt_window(argv[1], int(argv[2]), int(argv[3]), int(argv[4]), int(argv[5]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
