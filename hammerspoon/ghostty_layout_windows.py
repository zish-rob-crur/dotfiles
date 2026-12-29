"""Reconcile Ghostty surfaces with existing tmux sessions, without closing tmux panes."""
from pathlib import Path
import json
import subprocess
import sys
import time

TMUX = "/opt/homebrew/bin/tmux"
GROUPS = {"main": ("main-1",), "kite": ("kite",), "side": ("side-top", "side-down")}
LEGACY_GROUPS = (("extra",),)
STANDALONE = {"kite"}
MODES = {
    "laptop": ("main", "kite"),
    "office": ("main", "kite", "side"),
    "home": ("main", "kite", "side"),
}


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=8).strip()


def ghost(script):
    return run("/usr/bin/osascript", "-e", 'tell application "Ghostty"\n' + script + "\nend tell")


def font_size(mode, name):
    if mode == "presentation":
        return 20
    if mode == "laptop" or name == "kite":
        return 15
    return 16


def apply_fonts(mode, client=None):
    # Match by tty, never by window focus. Leave unrelated personal tabs alone.
    clients = run(TMUX, "list-clients", "-F", "#{client_tty}\t#{session_name}")
    actions = []
    for line in clients.splitlines():
        tty, name = line.split("\t")
        if client and client != tty:
            continue
        if not any(name in names for names in GROUPS.values()) or not tty.startswith("/dev/tty") or not tty[8:].isalnum():
            continue
        size = font_size(mode, name)
        actions.append(f'if (tty of t) is "{tty}" then perform action "set_font_size:{size}" on t')
    if actions:
        ghost("repeat with w in windows\nrepeat with p in tabs of w\nrepeat with t in terminals of p\n"
              + "\n".join(actions) + "\nend repeat\nend repeat\nend repeat")


def inventory():
    clients = dict(line.split("\t") for line in run(TMUX, "list-clients", "-F", "#{client_tty}\t#{session_name}").splitlines())
    lines = ghost('''
set output to ""
repeat with w in windows
    set output to output & (id of w)
    repeat with page in tabs of w
        set output to output & (ASCII character 9)
        repeat with t in terminals of page
            set output to output & (tty of t) & ","
        end repeat
    end repeat
    set output to output & linefeed
end repeat
return output''')
    result = {}
    for line in lines.splitlines():
        wid, *tabs = line.split("\t")
        result[wid] = tuple(tuple(clients.get(tty) for tty in tab.rstrip(",").split(",")) for tab in tabs)
    return result


def configuration(name):
    return '{command:"' + TMUX + ' attach-session -t =' + name + '"}'


def structure(group):
    return (GROUPS[group],)


def matches_window(group, tabs):
    if tabs == structure(group):
        return True
    # Additional personal tabs can live alongside the managed main tab.
    return (group == "main" and GROUPS["main"] in tabs
            and all(tab == GROUPS["main"] or all(name is None for name in tab)
                    for tab in tabs))


def prune_main_tabs(keep_wid):
    clients = set(run(TMUX, "list-clients", "-t", "=main-1", "-F", "#{client_tty}").splitlines())
    rows = ghost('''set output to ""
repeat with w in windows
    repeat with p in tabs of w
        if (count terminals of p) = 1 then
            set output to output & id of w & (ASCII character 9) & id of p & (ASCII character 9) & tty of first terminal of p & linefeed
        end if
    end repeat
end repeat
return output''')
    tabs = [line.split("\t") for line in rows.splitlines()]
    main_tabs = [(wid, tid, tty) for wid, tid, tty in tabs if tty in clients]
    keeper = next((row for row in main_tabs if row[0] == keep_wid), None)
    if keeper is None:
        raise RuntimeError("主窗口已变化，请重新应用布局")
    for row in main_tabs:
        if row == keeper:
            continue
        wid, tid, tty = row
        live = set(run(TMUX, "list-clients", "-t", "=main-1", "-F", "#{client_tty}").splitlines())
        if not {keeper[2], tty} <= live:
            continue
        ghost(f'''set w to first window whose id is "{wid}"
set p to first tab of w whose id is "{tid}"
if (count terminals of p) = 1 and tty of first terminal of p = "{tty}" then close tab p''')
        if tty in run(TMUX, "list-clients", "-t", "=main-1", "-F", "#{client_tty}").splitlines():
            raise RuntimeError("重复的 main-1 标签仍在使用")


def create(group, mode):
    names = GROUPS[group]
    script = 'set w to new window with configuration ' + configuration(names[0])
    if group == "side":
        direction = "down" if mode == "office" else "right"
        script += '\nsplit (first terminal of w) direction ' + direction + ' with configuration ' + configuration(names[1])
    return ghost(script + "\nreturn id of w")


def session_groups():
    try:
        rows = run(TMUX, "list-sessions", "-F", "#{session_name}|#{session_group}")
    except subprocess.CalledProcessError as error:
        if "no server running" in error.output or "No such file or directory" in error.output:
            return {}
        raise
    return dict(row.rsplit("|", 1) for row in rows.splitlines())


def ensure_sessions(desired):
    sessions = session_groups()
    if "main" in sessions and "main-1" not in sessions:
        run(TMUX, "rename-session", "-t", "=main", "main-1")
        sessions = session_groups()
    known = [name for group, names in GROUPS.items() if group not in STANDALONE for name in names]
    existing = [name for name in known if name in sessions]
    if len(existing) > 1:
        group = sessions[existing[0]]
        if not group or any(sessions[name] != group for name in existing):
            raise RuntimeError("现有布局会话分属不同 tmux 组，无法自动选择共享窗口")

    required = [(role, name) for role in desired for name in GROUPS[role]]
    for role, name in required:
        if name in sessions:
            continue
        if role in STANDALONE:
            cmd = [TMUX, "new-session", "-d", "-s", name, "-c", str(Path.home())]
            try:
                run(*cmd)
            except subprocess.CalledProcessError as error:
                if "duplicate session:" not in error.output:
                    raise
            sessions = session_groups()
            if name not in sessions:
                raise RuntimeError(f"无法创建独立会话 {name}")
            continue
        source = existing[0] if name == "main-1" and existing else "main-1"
        cmd = [TMUX, "new-session", "-d", "-s", name]
        if source != name:
            cmd.extend(["-t", source])
        else:
            cmd.extend(["-c", str(Path.home())])
        try:
            run(*cmd)
        except subprocess.CalledProcessError as error:
            if "duplicate session:" not in error.output:
                raise
        sessions = session_groups()
        if name not in sessions or (source != name and
                (not sessions[name] or sessions[name] != sessions.get(source))):
            raise RuntimeError(f"无法确认 {name} 与 {source} 共享窗口")


def side_stamp(wid, mode):
    surface = ghost('return id of first terminal of (first window whose id is "' + wid + '")')
    return mode + ":" + surface


def reconcile(mode):
    desired = MODES[mode]
    ensure_sessions(desired)
    current = inventory()
    keep = {}
    for group in desired:
        candidates = [wid for wid, names in current.items() if matches_window(group, names)]
        if group == "side" and candidates:
            # Ghostty does not expose its split axis. Match the surface we created
            # for this mode, even after a direct office-to-home transition.
            stamp = run(TMUX, "show-options", "-qv", "-t", "=side-top:", "@ghostty_side_layout")
            for wid in candidates:
                if side_stamp(wid, mode) == stamp:
                    keep[group] = wid
                    break
        elif candidates:
            keep[group] = next((wid for wid in candidates if len(current[wid]) > 1), candidates[0])
        if group not in keep:
            keep[group] = create(group, mode)
            if group == "side":
                run(TMUX, "set-option", "-t", "=side-top:", "@ghostty_side_layout",
                    side_stamp(keep[group], mode))
    for attempt in range(20):
        current = inventory()
        if all(matches_window(group, current.get(wid, ())) for group, wid in keep.items()):
            break
        time.sleep(.15)
    else:
        raise RuntimeError("Ghostty 未能接回所需 tmux 会话")
    managed_structures = tuple(structure(group) for group in GROUPS) + tuple((names,) for names in LEGACY_GROUPS)
    for wid, names in current.items():
        if wid in keep.values():
            continue
        if names not in managed_structures:
            continue
        if any(run(TMUX, "show-options", "-A", "-v", "-t", "=" + n + ":", "destroy-unattached") not in ("", "off") for tab in names for n in tab):
            raise RuntimeError("tmux 设置会在断开时删除会话，已保留窗口")
        if inventory().get(wid) == names:
            ghost('close window (first window whose id is "' + wid + '")')
            if wid in inventory():
                raise RuntimeError("Ghostty 窗口仍未关闭，请检查关闭确认")

    prune_main_tabs(keep["main"])
    run(TMUX, "set-option", "-g", "@screen-profile", mode)
    apply_fonts(mode)
    return keep


if __name__ == "__main__":
    try:
        if sys.argv[1] in ("presentation", "normal"):
            mode = sys.argv[1]
            if mode == "normal":
                mode = run(TMUX, "show-options", "-gqv", "@screen-profile") or "home"
            apply_fonts(mode, sys.argv[2])
        else:
            print(json.dumps(reconcile(sys.argv[1])))
    except (subprocess.SubprocessError, RuntimeError) as error:
        sys.exit(str(getattr(error, "output", None) or error))
