import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

CLI = Path(__file__).resolve().parents[1] / "bin/popup-service"


class Services(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "work tree"
        (self.root / "src").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.sock = str(Path(tmp.name) / "outer")
        self.env = dict(os.environ, TMUX=self.sock + ",999999,0")
        self.outer = ["tmux", "-f", "/dev/null", "-S", self.sock]
        self.t(self.outer, "new-session", "-ds", "primary", "sleep 90")
        self.addCleanup(self.kill, self.outer)
        self.env["TMUX_PANE"] = self.t(self.outer, "display-message", "-p", "#{pane_id}")
        pid = self.t(self.outer, "display-message", "-p", "#{pid}")
        self.inner = ["tmux", "-L", "work-shell-" + pid]
        self.addCleanup(self.kill, self.inner)

    def kill(self, cmd):
        subprocess.run(cmd + ["kill-server"], stderr=subprocess.DEVNULL)

    def t(self, cmd, *args):
        return subprocess.check_output(cmd + list(args), text=True).strip()

    def cli(self, *args, directory=None, ok=True):
        p = subprocess.run([CLI, *args], cwd=directory or self.root, env=self.env,
                           text=True, capture_output=True, timeout=8)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
        else:
            self.assertNotEqual(p.returncode, 0)
        return p.stdout.strip()

    def wait_for(self, value, *args):
        for _ in range(30):
            text = self.cli(*args)
            if value in text:
                return text
            time.sleep(.05)
        self.fail(text)

    def test_http_and_focus(self):
        fmt = "#{window_id} #{pane_id} #{window_layout}"
        before = self.t(self.outer, "display-message", "-p", fmt)
        (self.root / "src" / "index.html").write_text("popup-ok")
        server = """from http.server import HTTPServer, SimpleHTTPRequestHandler
s = HTTPServer(('127.0.0.1', 0), SimpleHTTPRequestHandler)
print('PORT', s.server_port, flush=True)
s.serve_forever()"""
        self.cli("start", "web", "--", sys.executable, "-c", server, directory=self.root / "src")
        logs = self.wait_for("PORT ", "logs", "web")
        port = int(logs.split("PORT ")[1].split()[0])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            self.assertEqual(r.read(), b"popup-ok")
        self.assertIn("2 web running", self.cli("list"))
        self.assertEqual(self.t(self.inner, "display-message", "-p", "#{window_index}"), "1")
        self.cli("start", "web", "--", "false", ok=False)
        self.assertIn("web running", self.cli("list", directory=self.root.parent))
        sibling = self.t(self.outer, "split-window", "-dP", "-F", "#{pane_id}", "sleep 90")
        self.assertIn("web running", self.cli("--pane", sibling, "list"))
        self.t(self.outer, "kill-pane", "-t", sibling)
        other = self.t(self.outer, "new-window", "-P", "-F", "#{pane_id}", "sleep 90")
        self.assertEqual(self.cli("--pane", other, "list"), "")
        self.assertIn("web running", self.cli("list"))
        self.cli("--pane", "%99999999", "stop", "web", ok=False)
        self.t(self.outer, "kill-pane", "-t", other)
        self.cli("stop", "web")
        self.assertIn("2 web exited", self.cli("list"))
        self.cli("start", "web", "--", "printf", "%s", "ok ' $HOME ;")
        self.wait_for("ok ' $HOME ;", "logs", "web")
        self.assertEqual(self.t(self.outer, "display-message", "-p", fmt), before)

    def test_manual_interrupt_returns_to_shell(self):
        directory = self.root / "src"
        self.cli("start", "demo", "--", "sh", "-c", "echo READY; exec sleep 60", directory=directory)
        self.wait_for("READY", "logs", "demo")
        pane = self.cli("list").split()[-1]
        self.t(self.inner, "send-keys", "-t", pane, "C-c")
        self.wait_for("demo exited", "list")
        fmt = "#{pane_dead} #{pane_current_command} #{pane_current_path}"
        self.assertEqual(self.t(self.inner, "display-message", "-pt", pane, fmt), f"0 zsh {directory.resolve()}")
        self.t(self.inner, "send-keys", "-t", pane, "echo PRIVATE-INPUT > proof; sleep 30", "Enter")
        for _ in range(100):
            if (directory / "proof").exists():
                break
            time.sleep(.05)
        self.assertEqual((directory / "proof").read_text().strip(), "PRIVATE-INPUT")
        logs = self.cli("logs", "demo")
        self.assertIn("READY", logs)
        self.assertNotIn("PRIVATE-INPUT", logs)
        self.assertIn("already exited", self.cli("stop", "demo"))
        self.cli("start", "demo", "--", "sleep", "60")
        self.assertNotEqual(pane, self.cli("list").split()[-1])
        self.assertEqual(self.cli("list").count("demo"), 1)
        self.cli("stop", "demo")
        self.assertIn("0 sleep", self.t(self.inner, "display-message", "-pt", pane, fmt))

    def test_missing_binary(self):
        self.cli("start", "bad", "--", "nonexistent-popup-service-test-command")
        self.wait_for("bad exited", "list")
        self.assertIn("nonexistent-popup-service-test-command", self.cli("logs", "bad"))
        pane = self.cli("list").split()[-1]
        self.assertEqual(self.t(self.inner, "display-message", "-pt", pane, "#{pane_dead}"), "0")

    def test_existing_popup(self):
        self.cli("start", "one", "--", "sleep", "60")
        self.t(self.inner, "new-window", "-n", "mine", "sleep 90")
        before = self.t(self.inner, "display-message", "-p", "#{pane_id}")
        self.cli("start", "two", "--", "sh", "-c", "echo failed; exit 1")
        self.wait_for("two exited", "list")
        self.assertIn("failed", self.cli("logs", "two"))
        self.assertEqual(before, self.t(self.inner, "display-message", "-p", "#{pane_id}"))
        self.cli("stop", "mine", ok=False)
        self.cli("stop", "one")


if __name__ == "__main__":
    unittest.main()
