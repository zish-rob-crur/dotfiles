"""Extract actionable references from tmux text. Never execute terminal content."""
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit


def git(*args):
    result = subprocess.run(["git", *args], capture_output=True, text=True, timeout=3)
    return result.stdout.strip() if result.returncode == 0 else ""


def merge_url(remote, number):
    if remote.startswith("git@"):
        remote = "ssh://" + remote.replace(":", "/", 1)
    url = urlsplit(remote)
    host = url.hostname or ""
    if "gitlab" not in host.split(".") and not host.startswith("gitlab-"):
        return ""
    project = url.path.strip("/").removesuffix(".git")
    if "/" not in project or not re.fullmatch(r"[\w./-]+", project):
        return ""
    return f"https://{host}/{project}/-/merge_requests/{number}"


TOKEN = re.compile(
    r'File "(?P<trace>[^"]+)", line (?P<line>\d+)'
    r'|(?P<url>https?://[^\s<>"\x27]+|(?:localhost|127\.0\.0\.1):\d{1,5}(?:/[^\s<>"\x27]*)?)'
    r'|(?P<file>[~.\w/-]+):(?P<row>\d+)(?::(?P<col>\d+))?'
    r'|(?<![\w/])(?P<mr>!\d+)\b|\b(?P<sha>[a-fA-F0-9]{7,40})\b'
    r'|(?P<path>(?:[~.\w-]*/)+[.\w/-]+)')


def targets(text):
    root = Path(git("rev-parse", "--show-toplevel") or ".")
    remote = git("remote", "get-url", "origin")
    seen = set()
    for line in reversed(text.splitlines()):
        for match in TOKEN.finditer(line):
            m = match.groupdict()
            if m["url"]:
                value = m["url"].rstrip(".,;:)]}")
                if not value.startswith(("http://", "https://")):
                    value = "http://" + value
            elif m["mr"]:
                value = merge_url(remote, m["mr"][1:])
            elif m["sha"]:
                value = "commit " + m["sha"]
            else:
                raw = m["file"] or m["trace"] or m["path"]
                try:
                    path = Path(raw).expanduser()
                    if not path.exists():
                        path = root / path
                    if not path.exists():
                        continue
                    value = str(path.resolve())
                except (OSError, RuntimeError):
                    continue
                row = m["line"] or m["row"]
                if row:
                    value += ":" + row + ":" + (m["col"] or "1")
            if value and value not in seen and value.isprintable():
                seen.add(value)
                yield value
                if len(seen) >= 80:
                    return


if __name__ == "__main__":
    for value in targets(sys.stdin.read()):
        print("[pane] " + value)
