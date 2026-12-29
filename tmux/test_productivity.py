"""Run against an isolated server, never the user's sessions or clipboard."""
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


history = module("terminal-history")
targets = module("screen-targets")
views = module("views")
layout = module("../hammerspoon/ghostty_layout_windows")


class Tools(unittest.TestCase):
    def test_output(self):
        self.assertEqual(history.last_output("P cmd\nOW abc\n- def\n- xyz\nP prompt\n"), ("abcdef\nxyz", "cmd"))
        self.assertEqual(history.last_output("P cmd\nO abc\nP true\nP prompt\n")[0], "")
        self.assertEqual(history.last_output("P cmd\nO \x1b[32m100%\x1b[0m\x1b[1;7m%\x1b[0m  \nP prompt\n")[0], "100%")
        with self.assertRaises(ValueError):
            history.last_output("- missing\nO truncated\nP prompt\n")

    def test_command_with_right_prompt(self):
        line = "echo hello"
        digest = hashlib.sha256(line.encode()).hexdigest()
        state = f"zsh|0|{len(line)}:{digest}|1"
        grid = f"P > {line}      13:47\nO hello\nP >"
        with patch.object(history, "tmux", side_effect=[state, grid, state]):
            self.assertEqual(history.last_text("%1", "both"), line + "\nhello")
        with patch.object(history, "tmux", side_effect=[state, grid.replace("echo","test"), state]):
            with self.assertRaises(ValueError):
                history.last_text("%1", "command")

    def test_references(self):
        with patch.object(targets, "git", side_effect=[str(ROOT), "git@gitlab.example.org:team/repo.git"]):
            rows = list(targets.targets('views.py:10:2\nFile "views.py", line 7\nlocalhost:8080/a !35 abc539e\nhttps://example.org/'))
        self.assertIn(str(ROOT/"views.py")+":10:2", rows)
        self.assertIn(str(ROOT/"views.py")+":7:1", rows)
        self.assertIn("http://localhost:8080/a", rows)
        self.assertIn("https://gitlab.example.org/team/repo/-/merge_requests/35", rows)
        self.assertIn("commit abc539e", rows)
        self.assertEqual(targets.merge_url("git@github.com:team/repo", "1"), "")

    def test_font_profiles(self):
        self.assertEqual([layout.font_size("office", n) for n in ["main-1", "side-top", "side-down", "kite"]], [16, 16, 16, 15])
        self.assertEqual([layout.font_size("home", n) for n in ["main-1", "kite", "side-top", "side-down"]], [16, 15, 16, 16])
        self.assertEqual([layout.font_size("laptop", n) for n in ["main-1", "kite"]], [15, 15])
        self.assertEqual(layout.font_size("presentation", "main-1"), 20)
        self.assertEqual(layout.MODES["laptop"], ("main", "kite"))
        self.assertEqual(layout.MODES["office"], ("main", "kite", "side"))
        self.assertEqual(layout.MODES["home"], ("main", "kite", "side"))
        self.assertNotIn("extra", layout.GROUPS)

    def test_home_ensure_sessions_keeps_kite_standalone(self):
        state = {"main-1": "main-1", "side-top": "main-1", "side-down": "main-1"}
        calls = []

        def fake_run(*args):
            calls.append(args)
            if args[1] == "new-session" and "kite" in args:
                state["kite"] = ""
            return ""

        with patch.object(layout, "session_groups", side_effect=lambda: dict(state)), \
             patch.object(layout, "run", side_effect=fake_run):
            layout.ensure_sessions(layout.MODES["home"])
        self.assertEqual(len(calls), 1)
        self.assertIn("kite", calls[0])
        self.assertNotIn("-t", calls[0])

    def test_branch_after_back(self):
        self.assertEqual(views.record(([1, 2, 3], 1), 4), ([1, 2, 4], 2))

    def test_back_skips_closed_and_forward_crosses_views(self):
        clients = "/dev/a\t/dev/a\tmain-1\tleft\t%1\tattached,focused\n/dev/b\t/dev/b\textra\tleft\t%2\tattached"
        log = '[[["extra","%2"],["extra","%9"],["main-1","%1"]],2]'
        with patch.object(views, "tm", side_effect=[clients, log, "%1 @1\n%2 @2", "", ""]) as tm, \
             patch.object(views.subprocess, "run") as run:
            run.return_value.returncode = 0
            views.navigate("back", "/dev/a")
            self.assertIn("=extra:@2", tm.call_args_list[3].args)
            self.assertIn("/dev/b", run.call_args.args[0])
            log = tm.call_args.args[-1]
            tm.side_effect = [clients, log, "%1 @1\n%2 @2", "", ""]
            views.navigate("forward", "/dev/b")
            self.assertIn("=main-1:@1", tm.call_args_list[-2].args)


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sock = str(Path(tmp.name) / "socket")
        self.env = dict(os.environ, TMUX=self.sock + ",0,0")
        self.t("new-session", "-d", "-s", "main-1", "-t", "left")
        self.addCleanup(self.t, "kill-server")
        self.t("source-file", str(ROOT / "productivity.conf"))

    def t(self, *args):
        return subprocess.check_output(["tmux", "-S", self.sock, "-f", "/dev/null", *args], env=self.env, text=True).strip()

    def focus(self):
        subprocess.run([sys.executable, str(ROOT/"views.py"), "focus", "$0"], check=True, env=self.env)

    def state(self):
        return self.t("display-message", "-pt", "main-1:", "#{status} #{pane-border-status} #{window_zoomed_flag}")

    def test_focus_toggle_and_auto_restore(self):
        self.t("set", "-g", "pane-border-status", "top")
        self.t("split-window", "-h", "/bin/sleep 90")
        self.assertEqual(self.state(), "on top 0")
        self.focus()
        self.assertEqual(self.state(), "off off 1")
        self.focus()
        self.assertEqual(self.state(), "on top 0")
        self.t("resize-pane", "-Z")
        self.focus()
        self.focus()
        self.assertEqual(self.state(), "on top 1")
        self.t("resize-pane", "-Z")
        self.focus()
        self.t("new-window", "/bin/sleep 90")
        for _ in range(40):
            if self.state() == "on top 0":
                break
            time.sleep(.05)
        self.assertEqual(self.state(), "on top 0")
        self.t("select-window", "-t", "main-1:0")
        self.assertEqual(self.state(), "on top 0")

    def test_swap_and_reverse(self):
        self.t("new-window", "-d", "/bin/sleep 90")
        self.t("new-session", "-d", "-s", "side-down", "-t", "left")
        self.t("select-window", "-t", "side-down:1")
        for view, idx in [("side-down", "1"), ("main-1", "0")]:
            subprocess.run([str(ROOT/"swap-views.sh"), view], check=True, env=self.env)
            self.assertEqual(self.t("display-message", "-pt", "main-1:", "#{window_index}"), idx)

    def test_popup_config(self):
        self.t("source-file", str(ROOT/"popup.conf"))
        self.assertIn("detach-client", self.t("list-keys", "-T", "prefix", "Space"))
        self.assertIn("pane_current_path", self.t("list-keys", "-T", "prefix", "c"))
        self.assertEqual(self.t("show", "-gv", "status"), "on")
        self.t("move-window", "-r", "-t", "main-1:")
        first = self.t("display", "-pt", "main-1:1", "#{pane_pid}")
        self.t("new-window", "-d", "-t", "main-1:", "/bin/sleep 90")
        self.assertEqual(self.t("list-windows", "-t", "main-1", "-F", "#{window_index}"), "1\n2")
        self.assertEqual(self.t("display", "-pt", "main-1:", "#{pane_pid}"), first)
