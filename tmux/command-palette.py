#!/usr/bin/env python3
"""Search named tmux actions; destructive actions require confirmation."""
import argparse
from itertools import combinations
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parent
ACTIONS = [
    ('preview-unread', '󰄬  Preview unread agent responses (HUD)'),
    ('completed-list', '  Browse completed agent windows'),
    ('ack-all', '󰎟  Mark all completed agents as read'),
    ('pin', '󰐃  Pin / Unpin current window'),
    ('toggle-theme', '󰔎  Toggle Light / Dark theme (glare / night)'),
    ('auto-theme', '󰖨  Enable automatic day / night theme'),
    ('restart-all', '  Restart all agents — Codex + Claude, all sessions'),
    ('restart-codex', '  Restart Codex agents — all sessions'),
    ('restart-claude', '✳  Restart Claude agents — all sessions'),
    ('browse', '  Browse tmux commands, keybindings and sessions'),
]


def dispatch(action, client, window):
    if action == 'preview-unread':
        subprocess.run(['/opt/homebrew/bin/hs', '-c', 'require("agent_preview").toggle_interactive()'], check=True)
    elif action == 'completed-list':
        command = shlex.join([
            str(ROOT / 'fzf-goto.sh'), '--view', 'completed', '--client', client, '--window-id', window,
        ])
        subprocess.run(['tmux', 'run-shell', '-b', command], check=True)
    elif action == 'ack-all':
        subprocess.run(['python3', str(ROOT / 'agent_preview.py'), 'ack-all'], check=True)
    elif action == 'pin':
        subprocess.run(['python3', str(ROOT / 'window_pin.py'), '--target', window, '--client', client], check=True)
    elif action in {'toggle-theme', 'auto-theme'}:
        sub = 'toggle' if action == 'toggle-theme' else 'auto'
        script = ROOT.parent / 'scripts' / 'theme-mode.sh'
        cmd = f'mode=$({shlex.quote(str(script))} {sub}) && tmux display-message -c {shlex.quote(client)} "Theme: $mode"'
        subprocess.run(['tmux', 'run-shell', '-b', cmd], check=True)
    elif action in {'restart-all', 'restart-codex', 'restart-claude'}:
        tool = action.removeprefix('restart-')
        command = shlex.join(['python3', str(ROOT / 'restart-assistant-panes.py'), '--tool', tool])
        label = 'Codex + Claude' if tool == 'all' else tool.title()
        subprocess.run(['tmux', 'confirm-before', '-t', client, '-p',
            f'Restart {label} in ALL sessions? Running work will be interrupted. (y/n)',
            'run-shell -b ' + shlex.quote(command)], check=True)
    elif action == 'browse':
        subprocess.run(['tmux', 'run-shell', '-b',
            shlex.quote(str(Path.home() / '.tmux/plugins/tmux-fzf/main.sh'))], check=True)
    else:
        raise ValueError('Unknown palette action')


def swap_pairs(source):
    rows = subprocess.check_output(
        ['tmux', 'list-sessions', '-F', '#{session_name}\t#{session_group}'], text=True)
    groups = dict(row.split('\t', 1) for row in rows.splitlines())
    group = groups.get(source)
    peers = sorted(name for name in groups if group and groups[name] == group)
    return {f'swap:{a}:{b}': (a, b) for a, b in combinations(peers, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', required=True)
    parser.add_argument('--window', required=True)
    parser.add_argument('--session')
    args = parser.parse_args()
    pairs = swap_pairs(args.session) if args.session else {}
    actions = ACTIONS + [(key, f'⇄  Swap Windows: {a} ↔ {b}') for key, (a, b) in pairs.items()]
    result = subprocess.run(['fzf-tmux', '-p', '-w', '70%', '-h', '40%', '-x', 'C', '-y', 'C', '--',
        '--layout=reverse', '--border=rounded', '--border-label= Commands ', '--border-label-pos=0', '--padding=1,2', '--no-multi', '--no-preview', '--delimiter=\t', '--with-nth=2',
        '--prompt=Commands > ', '--header=Type to search · Enter: run · Esc: cancel'],
        input=''.join(f'{key}\t{label}\n' for key, label in actions), text=True, capture_output=True)
    if result.returncode in (1, 130):
        return
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Could not open command palette')
    selection = result.stdout.strip()
    if selection:
        action = selection.split('\t', 1)[0]
        if action in pairs:
            subprocess.run([str(ROOT / 'swap-views.sh'), *pairs[action]], check=True)
        else:
            dispatch(action, args.client, args.window)


if __name__ == '__main__':
    main()
