"""Navigation by stable pane IDs, plus reversible tmux focus mode."""
import fcntl
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def tm(*args):
    return subprocess.check_output(["tmux", *args], text=True).rstrip("\n")


def focus(session, cleanup=False):
    saved = tm("show-options", "-qv", "-t", session, "@focus-mode")
    wid, zoom, count = tm("display-message", "-pt", session + ":",
                          "#{window_id} #{window_zoomed_flag} #{window_panes}").split()
    if saved:
        original, status, border, added_zoom = json.loads(saved)
        if cleanup and wid == original:
            return
        restore = ["set", "-t", session, "status", status] if status else ["set", "-ut", session, "status"]
        tm(*restore, ";", "set", "-ut", session, "@focus-mode")
        if original in tm("list-windows", "-t", session, "-F", "#{window_id}").splitlines():
            if border:
                tm("set", "-wt", original, "pane-border-status", border)
            else:
                tm("set", "-wut", original, "pane-border-status")
            if added_zoom and tm("display-message", "-pt", original, "#{window_zoomed_flag}") == "1":
                tm("resize-pane", "-Zt", original)
    elif not cleanup:
        if tm("list-sessions", "-F", "#{@focus-mode}").find('["' + wid + '"') >= 0:
            return
        status = tm("show-options", "-qv", "-t", session, "status")
        border = tm("show-options", "-wqv", "-t", wid, "pane-border-status")
        added = zoom == "0" and int(count) > 1
        tm("set", "-t", session, "@focus-mode", json.dumps([wid, status, border, added]),
           ";", "set", "-t", session, "status", "off", ";", "set", "-wt", wid, "pane-border-status", "off")
        if added:
            tm("resize-pane", "-Zt", wid)


def record(history, current):
    entries, pos = history
    if entries and entries[pos] == current:
        return history
    entries = (entries[:pos+1] + [current])[-100:]
    return entries, len(entries)-1


def navigate(action, client):
    clients = [line.split("\t") for line in tm("list-clients", "-F",
        "#{client_name}\t#{client_tty}\t#{session_name}\t#{session_group}\t#{pane_id}\t#{client_flags}").splitlines()]
    source = next((c for c in clients if (("focused" in c[5].split(",")) if action == "record" else c[0] == client)), None)
    if not source:
        return
    group = source[3] or source[2]
    peers = {c[2]: c for c in clients if (c[3] or c[2]) == group}
    key = "@view-trail-" + group
    history = json.loads(tm("show", "-gqv", key) or "[[], -1]")
    current = [source[2], source[4]]
    entries, pos = record(history, current)
    if action != "record":
        panes = dict(line.split() for line in tm("list-panes", "-s", "-t", "=" + source[2] + ":",
                                                 "-F", "#{pane_id} #{window_id}").splitlines())
        step = -1 if action == "back" else 1
        for i in range(pos + step, len(entries) if step > 0 else -1, step):
            session, pid = entries[i]
            if pid not in panes or entries[i] == current:
                continue
            peer = peers.get(session, source)
            wid = panes[pid]
            tm("select-pane", "-t", pid, ";", "select-window", "-t", "=" + peer[2] + ":" + wid)
            if peer != source:
                result = subprocess.run([str(ROOT / "focus-ghostty-window.sh"), "--session", session,
                    "--client", peer[0], "--tty", peer[1], "--window-id", wid, "--pane-id", pid])
                if result.returncode:
                    tm("select-window", "-t", "=" + source[2] + ":" + wid)
                    peer = source
            entries[i] = [peer[2], pid]
            pos = i
            break
        else:
            tm("display-message", "-c", client, "End of view history")
    if history != [entries, pos]:
        tm("set", "-g", key, json.dumps([entries, pos]))


if __name__ == "__main__":
    action, target = sys.argv[1:]
    # Focus hooks can run while a jump is still switching the Ghostty client.
    with open(__file__) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action in ("focus", "restore"):
            focus(target, action == "restore")
        else:
            navigate(action, target)
