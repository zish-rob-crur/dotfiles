"""Read plain text from the pane grid without a log file or a tmux paste buffer."""
from pathlib import Path
import hashlib
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def tmux(*args):
    return subprocess.check_output(["tmux", *args], text=True)


def last_output(grid):
    lines = []
    wrapped = False
    for row in grid.split("\n"):
        if not row:
            continue
        flags, _, text = row.partition(" ")
        # zsh shows a reverse-video % after output lacking a newline.
        text = re.sub(r"\x1b\[1;7m[%#]\x1b\[0m *$", "", text)
        text = re.sub(r"\x1b\[[0-9;:]*m", "", text)
        if wrapped:
            lines[-1][1] += text
        else:
            lines.append([flags, text])
        wrapped = "W" in flags
    prompts = [i for i, (flags, _) in enumerate(lines) if "P" in flags]
    if len(prompts) >= 2:
        begin, end = prompts[-2:]
        command = lines[begin][1]
        for start in range(begin + 1, end):
            if "O" in lines[start][0]:
                return "\n".join(row[1].rstrip() for row in lines[start:end]), command
        # A no-output command leaves only two adjacent prompt markers.
        if end == begin + 1:
            return "", command
    raise ValueError("No complete output in scrollback. Run a command in a new zsh first.")


def last_text(pane, mode):
    fmt = "#{pane_current_command}|#{pane_command_running}|#{@last-command}|#{pane_command_end_time}"
    state = tmux("display-message", "-p", "-t", pane, fmt).strip()
    cmd, running, stamp, _ = state.split("|")
    if cmd != "zsh" or running != "0":
        raise ValueError("Wait for the zsh prompt before copying.")
    grid = tmux("capture-pane", "-pFNe", "-S", "-", "-t", pane)
    output, prompt = last_output(grid)
    if tmux("display-message", "-p", "-t", pane, fmt).strip() != state:
        raise ValueError("Command changed. Try again.")
    if mode == "output":
        return output
    # Right prompts may remain on screen. Verify the exact span before copying.
    length, _, digest = stamp.partition(":")
    n = int(length) if length.isdecimal() else 0
    command = next((prompt[i:i+n] for i in range(len(prompt)-n+1)
                    if n and hashlib.sha256(prompt[i:i+n].encode()).hexdigest() == digest), None)
    if command is None:
        raise ValueError("Cannot isolate this command. Use Prefix h to select it.")
    return command if mode == "command" else command + "\n" + output


def view(pane):
    capture = tmux("capture-pane", "-pJ", "-S", "-", "-t", pane).rstrip("\n")
    subprocess.run(["nvim", "-u", "NONE", "-i", "NONE", "-n", "-R", "--cmd", "set nomodeline",
                    "-c", "setlocal buftype=nofile bufhidden=wipe noswapfile nomodifiable number wrap",
                    "-c", "set clipboard=unnamedplus", "-c", "nnoremap <buffer> q :qa!<CR>",
                    "-c", "nnoremap <buffer> gd gF", "-c", "normal! G", "-"],
                   input=capture.encode(), check=True)


if __name__ == "__main__":
    mode, pane = sys.argv[1:3]
    if mode == "view":
        view(pane)
    else:
        try:
            text = last_text(pane, mode)
            if not text:
                raise ValueError("Empty output. Clipboard unchanged.")
            subprocess.run([str(ROOT / "copy-to-clipboard.sh")], input=text.encode(), check=True)
            message = f"Copied {mode} ({len(text)} characters)"
        except ValueError as error:
            message = str(error)
        tmux("display-message", "-c", sys.argv[3], message)
