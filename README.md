# dotfiles

## Edit Anywhere

The reusable Hammerspoon, Ghostty Quick Terminal, OCR, and persistent Neovim
Server integration lives in this repository. See
[`edit-anywhere/README.md`](edit-anywhere/README.md) for installation and
operation, and
[`docs/edit-anywhere-neovim-server.md`](docs/edit-anywhere-neovim-server.md)
for the protocol and safety design.

## Bootstrap

```shell
scripts/bootstrap_dotfiles.sh --mode init
```

This links the managed dotfiles, installs TPM, links AstroNvim from
`~/GithubRepos/zish-rob-crur/AstroNvim`, installs the macOS package list from
`Brewfile`, and installs the default Node version through `nvm`. On macOS it
also rebuilds and installs the custom status font. `--skip-brew` requires `uv`
to be installed already.

For package-only refreshes:

```shell
scripts/install_brewfile_parallel.sh Brewfile
```

## oh my zsh

```shell
ln -s ~/GithubRepos/dotfiles/.zshrc .zshrc
ln -s ~/GithubRepos/dotfiles/.p10k.zsh .p10k.zsh
```

## vimrc

```shell
ln -s ~/GithubRepos/dotfiles/.vimrc .vimrc
```

### neoVim

```shell
ln -s ~/GithubRepos/zish-rob-crur/AstroNvim ~/.config/nvim
```

## Chrome auto-discard

The [Auto Tab Discard preset](chrome/auto-tab-discard.json) applies a 30-minute
background timer to selected reading URLs. In each Chrome profile, export your
current Auto Tab Discard settings before using **Options → Import** to load
the JSON. Import replaces the existing settings. Bootstrap skips this step.

## Ghostty

```shell
mkdir -p ~/.config/ghostty
ln -s ~/GithubRepos/dotfiles/ghostty/config ~/.config/ghostty/config
mkdir -p ~/.config/ghostty/shaders
ln -s ~/GithubRepos/dotfiles/ghostty/shaders/unfocused_mute.glsl ~/.config/ghostty/shaders/unfocused_mute.glsl
scripts/install_status_font.sh
```

Ghostty expects `Maple Mono NF CN`; `brew bundle --file Brewfile` installs it. `CodexStatusSymbols.ttf` provides the custom Codex and lightweight terminal status icons.

Both `scripts/bootstrap_dotfiles.sh --mode init` (or `--mode update`) and
`macos/init.sh` build the status font with Python 3.13 via `uv`, using the
builder's pinned dependencies. Builds use a temporary directory; an identical
installed font is left untouched, and a changed font is backed up before replacement.
The existing Codex outline is preserved in `fonts/codex.svg`; rebuilding no
longer depends on an image inside the locally installed Codex app. To refresh
the checked-in TTF, run `uv run --python 3.13 --script scripts/build_codex_status_font.py`.
Preview with `scripts/install_status_font.sh --dry-run`, or install into an
isolated directory with `scripts/install_status_font.sh --font-dir /tmp/status-font-test`.

OpenAI (`U+E00E`) and DeepSeek (`U+E00F`) use vendored LobeHub SVGs; their
fixed source revision, checksums, and license are documented in
[`fonts/lobehub/README.md`](fonts/lobehub/README.md). Initialization does not
download the SVGs. Ghostty's `font-codepoint-map` maps these symbols to
`Codex Status Symbols`, retaining Maple Mono for regular text. Reload Ghostty's
configuration after installing an updated font; restart Ghostty if it retains the old font.

## tmux

### Daily terminal shortcuts

Press `Ctrl+b`, release it, then use the key in the table.
Uppercase letters require Shift.

| Key | Action |
| --- | --- |
| `h` | Read a snapshot of scrollback in a clean, read-only Neovim popup. Use `/`, `n`, `V`, `y`, `gd` (file under cursor) and `q`. |
| `Space` | Open or hide a persistent shell for this tmux window. Repeat `Ctrl+b Space` inside to detach. Use `exit` to end only the selected shell. |
| `S` | Open a disposable shell. |
| `Ctrl+h` / `Ctrl+l` | Go back or forward through focused panes in this tmux group. History retains up to 100 visits and skips closed panes. |
| `X` | Exchange the current secondary view with `main-1`. From main, swap with the last peer (initially `side-top`). Use `F` and search for Swap to choose a pair. |
| `f` | Fastcopy a path. Choose **new buffer in current nvim** to open the file in the same tmux window’s editor. The [worktree] prefix shows the current editor’s working tree or, for a new pane or window, the selected file’s working tree. Existing buffers are reused. Use `Space Space` in AstroNvim to switch back. |
| `C` | Search references in the visible pane and 150 recent lines, followed by files. Select a file, `path:line:column`, Python traceback, URL, localhost port, commit or GitLab `!123`. |
| `Ctrl+y` | Copy the last complete zsh command output. Empty output leaves the clipboard unchanged. |
| `W` | Choose output, command, or both. |
| `Enter` | Toggle focus mode. It hides the session status and window pane headers, zooms the active pane and restores prior settings on exit or window switch. |

The popup shell runs on a separate tmux socket and stays outside the regular
session group and restore snapshots. Its initial directory is the invoking
pane's directory. Inside the popup, press `Ctrl+b c` to add a shell in the
current directory, `Ctrl+b 1` or `Ctrl+b 2` to select by number, and
`Ctrl+b n` or `Ctrl+b p` to cycle. Hiding the popup keeps all shells running.
Each outer window starts with one popup shell. All its panes share the same popup, even across directories and Git worktrees. Renumbering the window preserves its popup.

### Background services in the window popup

Agents can launch a foreground process in its own detached popup window.
From the service directory inside the worktree, run

```sh
popup-service list
popup-service start web -- npm run dev
popup-service logs web -n 60
popup-service stop web
```

Use `Ctrl+b Space` in the originating tmux window to open the popup, then `Ctrl+b w`
to choose a window named `svc-web` or similar. The popup stays hidden until
you open it. Starting a service preserves the current window in both tmux
servers. The service runs in the directory where the command was launched.
Service names are unique per outer window. If an agent lacks a valid
`TMUX_PANE`, specify the origin explicitly, e.g. `popup-service --pane %690 list`.
Inspect the logs and check the app's URL to verify readiness.
A running name cannot be reused. Stop sends Ctrl+C to the managed pane.
When the command exits or receives Ctrl+C, its tab becomes an interactive
login zsh in the launch directory. The tab keeps its scrollback and is
renamed to `zsh-NAME`. The service is marked `exited` and its log ends at
the handoff to zsh. Restarting the same name opens a new detached tab.
The previous shell remains yours until you type `exit`. Use a project
launcher that loads its own environment. The caller's
working directory and PATH are passed through, while other variables come
from the popup session. These processes survive hiding the popup, but do
not automatically resume after reboot.

Command copying uses tmux 3.8 grid flags and Powerlevel10k OSC 133 marks.
Start a new interactive zsh for these marks. In vi copy mode, `[` and `]`
jump between marked prompts. Command text is recovered from the grid and
checked against the last command's length and SHA-256 digest. For multiline
commands, leading spaces, truncated output or full-screen TUIs, use `h`.
The snapshot contains only the rows still available in tmux.

The Ghostty layout watcher keeps `main-1` and `kite` available across `laptop`,
`office`, and `home` modes, using 15 pt on the MacBook display and for `kite`,
and 16 pt on all other external display views.
In `F`, search for Presentation (20 pt) or Restore screen font.
Only managed Ghostty terminals are targeted. Applying a layout resets the size.

### Agent status

Codex, Claude and agy panes share compact window badges in the tmux status bar:

- blue `●`: working
- yellow `◆`: waiting for input or approval
- green `󰄬`: finished and not yet viewed
- red `×`: errored

Each window shows all active states, with counts for repeated states. For example,
`●2 󰄬` means two agents are running and one has an unread reply.

- `<prefix> A` jumps to another pane, prioritizing waiting, then errors, then
  unread completions. Within a priority, the oldest observed state wins.
- `<prefix> m` lists pending panes, including the current one, grouped by window.
- `<prefix> U` lists unread completions. Enter on a window targets a completed
  pane even when another agent is still running there.

One background refresher runs per tmux server and checks pane titles, agy hooks
and the bottom of the visible TUI every few seconds. Session-group aliases are deduped
by physical window/pane ID. Finished is acknowledged only after its pane is
selected in a focused tmux client; acknowledgment clears `unread` without
deleting the conversation ID used for recovery.

Codex completion notifications first pass through
`tmux/codex-notify-router.py`. Confirmed subagent completions (and unknown
thread identities) stop before Computer Use/Sky, the sidebar state, the badge,
and desktop notifications. Confirmed root completions are forwarded once;
Codex TUI notifications remain enabled only for approval requests.

An hourly, per-tmux-server daemon parks Codex panes that have stayed at an
empty composer for three days. It skips focused panes, active work, approval
dialogs, typed drafts, and sessions without a verified ID. A parked pane
returns to zsh and prints its session ID plus `codex resume <id>`. Change
`@codex-idle-park-seconds` or `@codex-idle-park-interval` in `.tmux.conf` to
adjust the defaults. Run `tmux/codex-idle-parker.py` for a dry run or add
`--apply` for a one-time cleanup.

From zsh, `cr` opens the current project's Codex resume picker, `crl` resumes
its latest session, and `cra` opens the picker across all projects.

Codex session titles are mirrored into tmux pane labels and the `<prefix> + g`
window/pane picker. Explicitly named sessions take priority; unnamed sessions
use the same generated thread title shown by Codex's resume picker.

tmux-resurrect and the command palette’s agent restart actions restore a Codex/Claude conversation only from
an ID in the current process command or from fresh state that matches the pane,
window, cwd, process lifetime, and tmux server generation. They never infer an
ID from scrollback. Unverified resurrect entries return to a login shell
instead of opening a resume picker. Saved granular permission/tool overrides
such as `--add-dir` and sandbox/approval settings are removed while safe
model/reasoning flags are preserved. Restored Codex sessions are normalized to
`--yolo`, and restored Claude sessions to `--dangerously-skip-permissions`; the
temporary assistant launcher keeps the same bypass-permissions behavior.

Both restore paths start the verified resume through an interactive login shell
(`$SHELL`, bash/zsh), invoking `codex` or `claude` by name so current aliases and
functions apply. Saved executable paths are used to verify availability, not to
bypass shell configuration. An alias/function must forward the supplied resume
arguments. After the agent exits, an interactive login shell remains available.

Assistant starts are staggered by 3 seconds by default. Resurrect snapshots store
0/3/6/... second delays before loading shell rc files; batch restart waits between
panes and rechecks process identity after waiting. Set
`TMUX_ASSISTANT_START_INTERVAL` in `tmux/.tmux.conf` to change the interval
(`0` disables it). `--dry-run` never waits or restarts processes. Existing snapshots
need a fresh tmux-resurrect save to receive this startup command.


## Install Package

### Mac OS

```shell
brew bundle --file Brewfile
```

The bootstrap script uses `scripts/install_brewfile_parallel.sh` for a faster
formula/cask install from the same `Brewfile`.

### Ubuntu

```shell
sudo apt install fzf fd-find ripgrep
```

```shell
mkdir -p ~/.tmux/plugins
git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
ln -s ~/GithubRepos/dotfiles/tmux/.tmux.conf .tmux.conf
tmux
<Ctrl-b> + I (install plugins)
<Ctrl-b> + r (reload tmux)
<Ctrl-b> + f (pick a visible path/URL with fastcopy)
<Ctrl-b> + C (pick a path, then copy it or open it in a new tmux pane/window with nvim)
```

The same path menu is available from zsh as `cpf [path]`. Use `cpf -a [path]`,
`cpf -r [path]`, or `cpf -f [path]` to directly copy an absolute path, a path
relative to the current directory, or a Finder file object.

## Git

- `~/.gitconfig` is linked from `git/.gitconfig`.
- Shared defaults live in `git/.gitconfig.shared`.
- Shared light `delta` theme lives in `git/.gitconfig.delta-light`.
- Machine-specific settings stay in `~/.gitconfig.local`.
- `~/.gitconfig` only includes the shared repo config and the local machine config.
- `git/.gitconfig.local.example` shows the expected local structure, including the optional `delta` include.

Personal machines can use this local identity:

```shell
git config --file ~/.gitconfig.local user.name zish
git config --file ~/.gitconfig.local user.email me@zish-rob-crur.com
```

Do not create `~/.gitconfig.local` on work machines unless a work identity is needed.

## Agent skills

Both bootstrap modes and the macOS and Linux init scripts link personal skills
from `~/GitHubRepos/zish-rob-crur/zish-skills`. They clone the repository from
GitHub when missing and reuse the local checkout, including uncommitted changes,
on subsequent runs. Each `skills/<name>/SKILL.md` gets its directory linked into
`~/.agents/skills` (Codex), `~/.claude/skills` (Claude Code), and
`~/.gemini/antigravity-cli/skills` (Antigravity CLI).

Edits to linked skills take effect in the linked files immediately. Rerun
`scripts/install_zish_skills.sh` to link newly added skills, or pass `--dry-run`
to preview changes. Conflicting entries are moved to a sibling `skills-backups`
directory. Dotfiles-specific skills live under `.agents/skills/` in this repo.

## Init My Dev Linux

```shell
curl -sS https://raw.githubusercontent.com/zish-rob-crur/dotfiles/main/linux/init_dev.sh  -o init_dev.sh
chmod +x init_dev.sh
./init_dev.sh
```

def 

### Pin active tmux windows

- `<prefix> Ctrl+p`: pin or unpin the current window; its window number is underlined in the status bar.
- `<prefix> w` searches panes in the current Git repository across linked worktrees.
  Outside Git, it matches the same working directory. Filters stay within this scope.
- `<prefix> g` searches the full session. `Ctrl+S` cycles
  `All → Pinned → Working → Completed`; the prompt names the current view.
  Search stays within that view; switching views keeps the query. `↑`/`↓` select windows,
  `Tab`/`Shift+Tab` cycle panes, and `Alt+p` toggles pin without closing the picker.
  Enter `%42` to jump to pane ID 42, including an idle shell, or `42` for window number 42.
  Default order: attention → working → idle → completed, with pins first within each state.
  Search results retain relevance ordering. `Ctrl+/` toggles the original pane preview.
- `<prefix> F` → search `Pin`: the same action via search.

A pin change keeps the popup open, the query and the selection. Pins belong to the
window, survive renaming and client detach/attach, and are shared by linked
sessions. tmux-resurrect's save and restore carry them across a server restart
(`~/.local/share/tmux/focus-pins.tsv`).

### Search tmux actions

`<prefix> F` opens the command palette directly. Type `pin`, `restart`, `codex`
or `claude` and press Enter. Restart actions cover all sessions in the current
server and require a `y` confirmation because they interrupt running agents.
Escape cancels. Batch restart is only available from the palette.
`<prefix> :` still opens the native tmux command prompt.

### Antigravity CLI (`agy`)

`macos/init.sh` and both init/update bootstrap entry points install the status
font on macOS and merge the agy lifecycle hooks. Re-running them preserves
existing hooks and skips an unchanged configuration.

`agy` panes have a custom pixel Antigravity glyph (`U+E010`) in Codex Status Symbols and participate in window search. Install the lifecycle integration with:

```sh
python3 tmux/agy-hook.py --install
```

The installer merges a `dotfiles-tmux` entry into `~/.gemini/config/hooks.json`,
backs up the existing file, and preserves other hooks (including Orca).
Reopen existing agy sessions if they have already loaded their hook configuration.
`PreInvocation` marks the pane as working and clears the previous unread marker.
`Stop` marks completion only for `model_stop` (documented) or `NO_TOOL_CALL` (observed in agy 1.5.7)
with `fullyIdle: true`; background
work, cancellation and errors do not produce a successful-completion notification.
Completion uses the existing tmux unread/acknowledgement state and Ghostty/macOS
notification transport. Duplicate completion events are ignored. The global hook
acts only when its inherited tmux server and foreground `agy` pane are valid;
IDE events and ambiguous/missing pane identities are ignored.

This integration adds identification, summaries and lifecycle notifications;
assistant batch restart/resurrect remains limited to its existing Codex/Claude
resume formats. Hook contract: [Antigravity hooks](https://antigravity.google/docs/hooks?tab=cli).
