"""Focus a numbered window already on display, or select it in the invoking session."""
import subprocess
import sys
from pathlib import Path

from goto_entries import FS, rows, visible_clients


def goto_number(client, session_id, number):
    fields = FS.join(("#{window_index}", "#{window_id}", "#{window_active}", "#{session_name}", "#{session_group}"))
    for index, window, active, session, group in rows(["list-windows", "-t", session_id, "-F", fields], 5):
        if index != number:
            continue
        if active == "1":
            return
        peer = visible_clients(client, session, group).get(window)
        if peer:
            peer_session, peer_client, tty = peer
            focus = Path(__file__).with_name("focus-ghostty-window.sh")
            if subprocess.run([focus, "--session", peer_session, "--client", peer_client,
                               "--tty", tty, "--window-id", window]).returncode == 0:
                return
        subprocess.run(["tmux", "select-window", "-t", f"{session_id}:{window}"], check=True)
        return
    subprocess.run(["tmux", "display-message", "-c", client, f"No window {number}"])


if __name__ == "__main__":
    goto_number(*sys.argv[1:])
