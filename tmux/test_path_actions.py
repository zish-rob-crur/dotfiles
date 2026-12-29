"""path-actions.sh: fastcopy copy, wrapped path recovery, and smart nvim pane/window actions."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / 'path-actions.sh'


class PathActionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = Path(self.tmp.name) / 'bin'
        self.bin.mkdir()
        self.log = Path(self.tmp.name) / 'calls.log'
        self.panes = '%5\tzsh\n'
        self.pane_Geometry = '%5\t200\t50\n'
        self.captured = ''

        self._write_exe('tmux', """#!/usr/bin/env bash
printf 'tmux %s\\n' "$*" >> "$TEST_LOG"
case "$1" in
  load-buffer) cat > "$TEST_LOG.buf" ;;
  display-message)
    if [[ "$*" == *"pane_current_path"* ]]; then
      echo "$FAKE_NVIM_CWD"
    else
      echo '@9'
    fi
    ;;
  list-clients)
    if [[ -n "${FAKE_CLIENTS:-}" ]]; then
      printf '%b' "$FAKE_CLIENTS"
    else
      printf '%%5 main /dev/ttys001\\n'
    fi
    ;;
  list-panes)
    if [[ "$*" == *"pane_width"* ]]; then
      printf '%b' "$FAKE_GEOMETRY"
    else
      printf '%b' "$FAKE_PANES"
    fi
    ;;
  capture-pane) printf '%s' "$FAKE_CAPTURED" ;;
esac
""")
        self._write_exe('pbcopy', """#!/usr/bin/env bash
cat > "$TEST_LOG.clip"
""")
        self._write_exe('fzf', """#!/usr/bin/env bash
printf '%s\\n' "$*" > "$TEST_LOG.fzf_args"
cat > "$TEST_LOG.choices"
sed -n "${TEST_CHOICE:-1}p" "$TEST_LOG.choices"
""")
        self._write_exe('nvim', """#!/usr/bin/env bash
exit 0
""")
        self._write_exe('open', """#!/usr/bin/env bash
printf 'open %s\\n' "$*" >> "$TEST_LOG"
""")

    def _write_exe(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def _env(self, **extra):
        env = dict(
            os.environ,
            PATH=f"{self.bin}:{os.environ.get('PATH', '')}",
            TEST_LOG=str(self.log),
            TMUX='/tmp/tmux,1,0',
            FAKE_PANES=self.panes,
            FAKE_GEOMETRY=self.pane_Geometry,
            FAKE_CAPTURED=self.captured,
        )
        env.update(extra)
        return env

    def test_fastcopy_non_path_only_copies(self):
        subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input='deadbeef1234',
                       text=True, check=True, cwd=self.tmp.name,
                       env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
        self.assertEqual(Path(f'{self.log}.buf').read_text(), 'deadbeef1234')
        self.assertNotIn('run-shell', self.log.read_text())

    def test_fastcopy_wrapped_path_unwraps_and_schedules_popup(self):
        docs = Path(self.tmp.name) / 'services' / 'calle-evals' / 'docs'
        docs.mkdir(parents=True)
        target = docs / 'barsec-b01-draft.yaml'
        target.write_text('ok: true\n')

        wrapped = f"{docs.parent}/   \n  docs/barsec-b01-draft.yaml"
        subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input=wrapped,
                       text=True, check=True, cwd=self.tmp.name,
                       env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
        self.assertEqual(Path(f'{self.log}.buf').read_text(), str(target))
        self.assertIn('run-shell -b -d 0.08', self.log.read_text())
        self.assertIn('--open-popup', self.log.read_text())

    def test_fastcopy_selects_and_copies_path_with_wrapped_extension(self):
        config = SCRIPT.with_name('.tmux.conf').read_text().splitlines()
        prefix = "set-option -g @fastcopy-regex-path '"
        regex = next(line for line in config if line.startswith(prefix))[len(prefix):-1]
        for folder, filename in [('delivery', 'changes.html'), ('runs/本次报告/qa', 'review.md')]:
            with self.subTest(filename=filename):
                target = Path(folder) / filename
                disk_path = Path(self.tmp.name) / target
                disk_path.parent.mkdir(parents=True)
                disk_path.touch()
                wrapped = f'{target.with_suffix("")}.\n  {target.suffix[1:]}'
                pane = f'  报告文件：{wrapped}    \n  • 下一项\n'
                match = subprocess.run(['rg', '-Uo', '--replace', '$1', '--', regex],
                                       input=pane, text=True, capture_output=True, check=True)
                selected = match.stdout.removesuffix('\n')
                self.assertEqual(selected, wrapped)
                subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input=selected,
                               text=True, check=True, cwd=self.tmp.name,
                               env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
                self.assertEqual(Path(f'{self.log}.buf').read_text(), str(target))
                self.assertIn('--open-popup', self.log.read_text())

    def test_fastcopy_recovers_wrapped_tail_from_capture_pane(self):
        docs = Path(self.tmp.name) / 'services' / 'calle-evals' / 'docs'
        docs.mkdir(parents=True)
        target = docs / 'barsec-b01-draft.yaml'
        target.write_text('ok: true\n')

        self.captured = f"直接看 ({docs.parent}/   ⌄\ndocs/barsec-b01-draft.yaml)。\n"
        subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input=str(docs.parent),
                       text=True, check=True, cwd=self.tmp.name,
                       env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
        self.assertEqual(Path(f'{self.log}.buf').read_text(), str(target))
        self.assertIn(str(target), self.log.read_text())

    def test_fastcopy_recovers_wrapped_unicode_filename(self):
        folder = Path(self.tmp.name) / '2026 Q3 Agent Engineer'
        folder.mkdir()
        target = folder / 'Take-home-Goal Mode Coding Agent · 对外版.md'
        target.touch()
        self.captured = f'({folder}/   ⌄\n{target.name})'
        subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input=str(folder),
                       text=True, check=True, cwd=self.tmp.name,
                       env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
        self.assertEqual(Path(f'{self.log}.buf').read_text(), str(target))

    def test_default_choice_without_nvim_pane_splits_largest_pane_smartly(self):
        target = Path(self.tmp.name) / 'note.md'
        target.write_text('hello')
        # %5 is narrow (80x50), %6 is larger but taller/narrower (100x50 -> 100 <= 2.5*50 -> -v)
        self.pane_Geometry = '%5\t80\t50\n%6\t100\t50\n'
        subprocess.run(['bash', str(SCRIPT), '--cwd', self.tmp.name, '--pane', '%5', '--', str(target)],
                       text=True, check=True, cwd=self.tmp.name, env=self._env())
        choices = Path(f'{self.log}.choices').read_text().splitlines()
        self.assertEqual(choices[:2], ['new tmux pane + nvim', 'new tmux window + nvim'])
        self.assertIn('--preview=', Path(f'{self.log}.fzf_args').read_text())
        self.assertIn('bat --style=numbers,changes', Path(f'{self.log}.fzf_args').read_text())
        self.assertIn('split-window -v -c', self.log.read_text())
        self.assertIn('-t %6', self.log.read_text())

        # When largest pane is wide (200x50 -> 200 > 2.5*50 -> -h)
        self.log.write_text('')
        self.pane_Geometry = '%5\t80\t50\n%7\t200\t50\n'
        subprocess.run(['bash', str(SCRIPT), '--cwd', self.tmp.name, '--pane', '%5', '--', str(target)],
                       text=True, check=True, cwd=self.tmp.name, env=self._env())
        self.assertIn('split-window -h -c', self.log.read_text())
        self.assertIn('-t %7', self.log.read_text())

    def test_traceback_and_line_column_target(self):
        path = Path(self.tmp.name) / "note.py"
        path.write_text("pass")
        self.panes = "%8\tnvim\n"
        for reference, position in [('File "note.py", line 7', '7,1'), ('note.py:12:4', '12,4')]:
            self.captured = reference
            self.log.write_text("")
            subprocess.run(["bash", str(SCRIPT), "--pane", "%5"], cwd=self.tmp.name, env=self._env(), check=True)
            self.assertIn(f"call cursor({position})", self.log.read_text())

    def test_default_choice_opens_listed_buffer_in_existing_nvim(self):
        target = Path(self.tmp.name) / 'note.md'
        target.write_text('hello')
        self.panes = '%5\tzsh\n%8\tnvim\n'
        subprocess.run(['bash', str(SCRIPT), '--cwd', self.tmp.name, '--pane', '%5', '--', str(target)],
                       text=True, check=True, cwd=self.tmp.name, env=self._env())
        choices = Path(f'{self.log}.choices').read_text().splitlines()
        self.assertEqual(choices[:4], ['new buffer in current nvim', 'replace in current window nvim', 'new tmux pane + nvim', 'new tmux window + nvim'])
        calls = self.log.read_text()
        self.assertIn('send-keys -t %8 -l :if &buftype !=#', calls)
        self.assertIn(str(target.resolve()), calls)
        self.assertIn('select-pane -t %8', calls)
        self.assertIn("execute 'badd '", calls)
        self.assertIn("execute 'hide buffer '", calls)
        self.assertNotIn("split-window", calls)

    def test_worktree_prefix_distinguishes_editor_from_file(self):
        repo = Path(self.tmp.name) / "botlab2"
        wt = repo.with_name("botlab2.feat-demo")
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=test", "-c", "user.email=test@example.org",
                        "commit", "-qm", "init", "--allow-empty", "--no-gpg-sign"], check=True)
        subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "--detach", str(wt)], check=True)
        (wt / "docs").mkdir()
        target = repo / "note.md"
        target.write_text("hello")
        self.panes = "%8\tnvim\n"
        subprocess.run(["bash", str(SCRIPT), "--pane", "%5", "--", str(target)], cwd=self.tmp.name,
                       env=self._env(FAKE_NVIM_CWD=str(wt / "docs")), check=True)
        choices = Path(f"{self.log}.choices").read_text().splitlines()
        self.assertEqual(choices[:4], [
            "[botlab2.feat-demo] new buffer in current nvim",
            "[botlab2.feat-demo] replace in current window nvim",
            "[botlab2] new tmux pane + nvim",
            "[botlab2] new tmux window + nvim",
        ])
        self.assertIn("select-pane -t %8", self.log.read_text())

    def test_replace_still_available_and_prefers_source_editor(self):
        target = Path(self.tmp.name) / "note.md"
        target.write_text("hello")
        self.panes = "%8\tnvim\n%5\tnvim\n"
        subprocess.run(["bash", str(SCRIPT), "--pane", "%5", "--", str(target)],
                       cwd=self.tmp.name, env=self._env(TEST_CHOICE="2"), check=True)
        calls = self.log.read_text()
        self.assertIn("execute 'edit '", calls)
        self.assertNotIn("hide buffer", calls)
        self.assertIn("select-pane -t %5", calls)

    def test_html_file_puts_open_in_browser_first(self):
        target = Path(self.tmp.name) / 'report.html'
        target.write_text('<h1>Report</h1>')
        subprocess.run(['bash', str(SCRIPT), '--cwd', self.tmp.name, '--pane', '%5', '--', str(target)],
                       text=True, check=True, cwd=self.tmp.name, env=self._env())
        choices = Path(f'{self.log}.choices').read_text().splitlines()
        self.assertEqual(choices[0], 'open in browser')
        self.assertIn(f'open {target.resolve()}', self.log.read_text())

    def test_fastcopy_path_with_spaces_and_space_wrap_unwraps_cleanly(self):
        folder = Path(self.tmp.name) / 'Interview' / '2026 Q3 Agent Engineer' / 'Candidates' / 'Zeng-Qiwen'
        folder.mkdir(parents=True)
        target = folder / 'Interview Details.md'
        target.write_text('# Notes\n')

        wrapped = 'Interview/2026 Q3 Agent Engineer/Candidates/Zeng-Qiwen/Interview\n  Details.md'
        subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input=wrapped,
                       text=True, check=True, cwd=self.tmp.name,
                       env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
        self.assertEqual(
            Path(f'{self.log}.buf').read_text(),
            'Interview/2026 Q3 Agent Engineer/Candidates/Zeng-Qiwen/Interview Details.md',
        )
        self.assertIn('run-shell -b -d 0.08', self.log.read_text())
        self.assertIn(r'Interview\ Details.md', self.log.read_text())

    def test_http_url_fastcopy_triggers_popup_and_opens_browser(self):
        url = 'http://localhost:5174/assistant/threads/9d8bf715-0d92-4136-8c95-9a29fde569fb'
        subprocess.run(['bash', str(SCRIPT), '--fastcopy'], input=url,
                       text=True, check=True, cwd=self.tmp.name,
                       env=self._env(FASTCOPY_TARGET_PANE_ID='%5'))
        self.assertEqual(Path(f'{self.log}.buf').read_text(), url)
        self.assertIn('run-shell -b -d 0.08', self.log.read_text())

        self.log.write_text('')
        subprocess.run(['bash', str(SCRIPT), '--cwd', self.tmp.name, '--pane', '%5', '--', url],
                       text=True, check=True, cwd=self.tmp.name, env=self._env())
        choices = Path(f'{self.log}.choices').read_text().splitlines()
        self.assertEqual(choices[0], 'open in browser')
        self.assertIn(f'open {url}', self.log.read_text())

    def test_open_popup_prefers_most_recently_active_client_on_shared_session(self):
        fake_clients = (
            '%5 side-top /dev/ttys000 1798075366 attached,UTF-8\n'
            '%5 side-top /dev/ttys011 1798096357 attached,UTF-8\n'
        )
        subprocess.run(
            ['bash', str(SCRIPT), '--open-popup', '--cwd', self.tmp.name, '--pane', '%5', '--', 'notes.md'],
            text=True,
            check=True,
            cwd=self.tmp.name,
            env=self._env(FAKE_CLIENTS=fake_clients),
        )
        calls = self.log.read_text()
        self.assertIn('display-popup', calls)
        self.assertIn('-c /dev/ttys011', calls)
        self.assertNotIn('-c /dev/ttys000', calls)


if __name__ == '__main__':
    unittest.main()
