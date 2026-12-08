import importlib.util
import os
import tempfile
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('palette', Path(__file__).with_name('command-palette.py'))
palette = importlib.util.module_from_spec(spec)
spec.loader.exec_module(palette)


class PaletteTests(unittest.TestCase):
    @patch.object(palette.subprocess, 'run')
    def test_restarts_only_request_confirmation(self, run):
        for tool in ('all', 'codex', 'claude'):
            palette.dispatch('restart-' + tool, '/dev/test', '@12')
            args = run.call_args.args[0]
            self.assertEqual(args[:5], ['tmux', 'confirm-before', '-t', '/dev/test', '-p'])
            self.assertIn('ALL sessions', args[5])
            self.assertIn('--tool ' + tool, args[6])
            self.assertEqual(run.call_count, ('all', 'codex', 'claude').index(tool) + 1)

    @patch.object(palette.subprocess, 'run')
    def test_pin_uses_captured_window_and_client(self, run):
        palette.dispatch('pin', '/dev/test', '@12')
        self.assertEqual(run.call_args.args[0][-4:], ['--target', '@12', '--client', '/dev/test'])

    @patch.object(palette.subprocess, 'run')
    def test_preview_actions_dispatch_without_confirmation(self, run):
        palette.dispatch('preview-unread', '/dev/test', '@12')
        self.assertIn('agent_preview', ' '.join(run.call_args.args[0]))

        palette.dispatch('completed-list', '/dev/test', '@12')
        self.assertEqual(run.call_args.args[0][:3], ['tmux', 'run-shell', '-b'])
        self.assertIn('--view completed', run.call_args.args[0][3])

        palette.dispatch('ack-all', '/dev/test', '@12')
        self.assertEqual(run.call_args.args[0][-1], 'ack-all')

        palette.dispatch('toggle-theme', '/dev/test', '@12')
        self.assertEqual(run.call_args.args[0][:3], ['tmux', 'run-shell', '-b'])
        self.assertIn('theme-mode.sh toggle', run.call_args.args[0][3])

    @patch.object(palette.subprocess, 'run')
    def test_unknown_action_never_executes(self, run):
        with self.assertRaises(ValueError):
            palette.dispatch('restart-all; bad-command', '/dev/test', '@12')
        run.assert_not_called()

    @patch.object(palette.subprocess, 'check_output')
    def test_palette_only_offers_swaps_within_the_current_group(self, sessions):
        sessions.return_value = 'extra\tleft\nmain-1\tleft\nside-down\tleft\nside-top\tleft\nother\tright\n'
        for source in ('extra', 'main-1', 'side-down', 'side-top'):
            pairs = palette.swap_pairs(source)
            self.assertEqual(len(pairs), 6)
            self.assertTrue(all('other' not in pair for pair in pairs.values()))

    @patch.object(palette, 'dispatch')
    @patch.object(palette.subprocess, 'run')
    def test_cancel_does_nothing(self, run, dispatch):
        run.return_value = subprocess.CompletedProcess([], 130, '', '')
        with patch('sys.argv', ['palette', '--client', '/dev/test', '--window', '@12']):
            palette.main()
        dispatch.assert_not_called()


class SwapWorkflowTests(unittest.TestCase):
    def test_swap_from_third_view_then_swap_back_from_participating_view(self):
        # Use a private server. The picker searches actual palette rows with fzf;
        # --filter replaces typing and Enter so no attached terminal is needed.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            socket = str(root / 'tmux.sock')
            env = dict(os.environ, TMUX=f'{socket},0,0', FZF_DEFAULT_OPTS='',
                       PATH=f"{root}:{os.environ['PATH']}")
            picker = root / 'fzf-tmux'
            picker.write_text('#!/bin/sh\nexec fzf --filter="extra main"\n')
            picker.chmod(0o755)

            def tmux(*args):
                return subprocess.check_output(
                    ['tmux', '-S', socket, '-f', '/dev/null', *args], env=env, text=True).strip()

            names = ['main-1', 'extra', 'side-top', 'side-down']

            def views():
                return [tmux('display-message', '-p', '-t', f'={name}:', '#{window_id}') for name in names]

            def window_numbers():
                return tmux('list-windows', '-t', names[0], '-F', '#{window_index}:#{window_id}')

            tmux('new-session', '-d', '-s', names[0], '-t', 'left')
            try:
                for index, name in enumerate(names[1:], 5):
                    tmux('new-window', '-d', '-t', f'main-1:{index}')
                    tmux('new-session', '-d', '-s', name, '-t', 'left')
                    tmux('select-window', '-t', f'{name}:{index}')
                numbers = window_numbers()
                before = views()
                self.assertEqual(len(set(before)), 4)
                swapped = [before[1], before[0], *before[2:]]
                for source, expected in [('side-top', swapped), ('main-1', before)]:
                    subprocess.run(['python3', str(Path(__file__).with_name('command-palette.py')),
                                    '--session', source, '--client', 'test', '--window', '@0'],
                                   env=env, check=True, timeout=10)
                    self.assertEqual(views(), expected)
                    self.assertEqual(window_numbers(), numbers)
            finally:
                tmux('kill-server')


if __name__ == '__main__':
    unittest.main()
