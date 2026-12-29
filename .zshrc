# Give Codex skill loading enough file descriptors without lowering a higher limit.
if [[ "$(ulimit -Sn)" != unlimited ]] && (( $(ulimit -Sn) < 10240 )); then
    ulimit -Sn 10240 2>/dev/null
fi

if [[ "$TERM_PROGRAM" == "vscode" ]]; then
    unset RPROMPT
    typeset -g POWERLEVEL9K_DISABLE_RPROMPT=true
fi

# Enable Powerlevel10k instant prompt. Should stay close to the top of ~/.zshrc.
# Initialization code that may require console input (password prompts, [y/n]
# confirmations, etc.) must go above this block; everything else may go below.
if [[ -r "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh" ]]; then
  source "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh"
fi

# If you come from bash you might have to change your $PATH.
# export PATH=$HOME/bin:/usr/local/bin:$PATH

# Path to your oh-my-zsh installation.
export ZSH="$HOME/.oh-my-zsh"

# Set name of the theme to load --- if set to "random", it will
# load a random theme each time oh-my-zsh is loaded, in which case,
# to know which specific one was loaded, run: echo $RANDOM_THEME
# See https://github.com/ohmyzsh/ohmyzsh/wiki/Themes
ZSH_THEME="robbyrussell"

# Set list of themes to pick from when loading at random
# Setting this variable when ZSH_THEME=random will cause zsh to load
# a theme from this variable instead of looking in $ZSH/themes/
# If set to an empty array, this variable will have no effect.
# ZSH_THEME_RANDOM_CANDIDATES=( "robbyrussell" "agnoster" )

# Uncomment the following line to use case-sensitive completion.
# CASE_SENSITIVE="true"

# Uncomment the following line to use hyphen-insensitive completion.
# Case-sensitive completion must be off. _ and - will be interchangeable.
# HYPHEN_INSENSITIVE="true"

# Uncomment one of the following lines to change the auto-update behavior
# zstyle ':omz:update' mode disabled  # disable automatic updates
# zstyle ':omz:update' mode auto      # update automatically without asking
# zstyle ':omz:update' mode reminder  # just remind me to update when it's time

# Uncomment the following line to change how often to auto-update (in days).
# zstyle ':omz:update' frequency 13

# Uncomment the following line if pasting URLs and other text is messed up.
# DISABLE_MAGIC_FUNCTIONS="true"

# Uncomment the following line to disable colors in ls.
# DISABLE_LS_COLORS="true"

# Uncomment the following line to disable auto-setting terminal title.
# DISABLE_AUTO_TITLE="true"

# Uncomment the following line to enable command auto-correction.
# ENABLE_CORRECTION="true"

# Uncomment the following line to display red dots whilst waiting for completion.
# You can also set it to another string to have that shown instead of the default red dots.
# e.g. COMPLETION_WAITING_DOTS="%F{yellow}waiting...%f"
# Caution: this setting can cause issues with multiline prompts in zsh < 5.7.1 (see #5765)
# COMPLETION_WAITING_DOTS="true"

# Uncomment the following line if you want to disable marking untracked files
# under VCS as dirty. This makes repository status check for large repositories
# much, much faster.
# DISABLE_UNTRACKED_FILES_DIRTY="true"

# Uncomment the following line if you want to change the command execution time
# stamp shown in the history command output.
# You can set one of the optional three formats:
# "mm/dd/yyyy"|"dd.mm.yyyy"|"yyyy-mm-dd"
# or set a custom format using the strftime function format specifications,
# see 'man strftime' for details.
# HIST_STAMPS="mm/dd/yyyy"

# Would you like to use another custom folder than $ZSH/custom?
# ZSH_CUSTOM=/path/to/new-custom-folder

# Which plugins would you like to load?
# Standard plugins can be found in $ZSH/plugins/
# Custom plugins may be added to $ZSH_CUSTOM/plugins/
# Example format: plugins=(rails git textmate ruby lighthouse)
# Add wisely, as too many plugins slow down shell startup.
plugins=(git)

if [ -f "$ZSH/oh-my-zsh.sh" ]; then
    source $ZSH/oh-my-zsh.sh
fi

# User configuration

# export MANPATH="/usr/local/man:$MANPATH"

# You may need to manually set your language environment
# export LANG=en_US.UTF-8

# Preferred editor for local and remote sessions
# if [[ -n $SSH_CONNECTION ]]; then
#   export EDITOR='vim'
# else
#   export EDITOR='mvim'
# fi

# Compilation flags
# export ARCHFLAGS="-arch x86_64"

# Set personal aliases, overriding those provided by oh-my-zsh libs,
# plugins, and themes. Aliases can be placed here, though oh-my-zsh
# users are encouraged to define aliases within the ZSH_CUSTOM folder.
# For a full list of active aliases, run `alias`.
#
# Example aliases
# alias zshconfig="mate ~/.zshrc"
# alias ohmyzsh="mate ~/.oh-my-zsh"
### Added by Zinit's installer
# Determine OS type

case "$(uname -s)" in
    Linux*)     os=Linux;;
    Darwin*)    os=Mac;;
    *)          os=Unknown;;
esac

if [ "$os" = "Mac" ]; then    
    eval "$(/opt/homebrew/bin/brew shellenv)"
fi

if [[ ! -f $HOME/.local/share/zinit/zinit.git/zinit.zsh ]]; then
    print -P "%F{33} %F{220}Installing %F{33}ZDHARMA-CONTINUUM%F{220} Initiative Plugin Manager (%F{33}zdharma-continuum/zinit%F{220})…%f"
    command mkdir -p "$HOME/.local/share/zinit" && command chmod g-rwX "$HOME/.local/share/zinit"
    command git clone https://github.com/zdharma-continuum/zinit "$HOME/.local/share/zinit/zinit.git" && \
        print -P "%F{33} %F{34}Installation successful.%f%b" || \
        print -P "%F{160} The clone has failed.%f%b"
fi

source "$HOME/.local/share/zinit/zinit.git/zinit.zsh"
autoload -Uz _zinit
(( ${+_comps} )) && _comps[zinit]=_zinit

# Load a few important annexes, without Turbo
# (this is currently required for annexes)
zinit light-mode for \
    zdharma-continuum/zinit-annex-as-monitor \
    zdharma-continuum/zinit-annex-bin-gem-node \
    zdharma-continuum/zinit-annex-patch-dl \
    zdharma-continuum/zinit-annex-rust

### End of Zinit's installer chunk

# zinit plugins
# fzf-tab: Tab completion through fzf. It needs compinit (run by oh-my-zsh above)
# and must load before plugins that wrap widgets (autosuggestions, highlighting).
zinit light Aloxaf/fzf-tab
zstyle ':completion:*' menu no                          # fzf-tab replaces the menu
zstyle ':completion:*:descriptions' format '[%d]'       # group headers; < and > switch groups
zstyle ':completion:*' list-colors ${(s.:.)LS_COLORS}
zstyle ':fzf-tab:complete:cd:*' fzf-preview 'ls -1 --color=always $realpath'
zinit light zsh-users/zsh-autosuggestions
zinit light zdharma-continuum/fast-syntax-highlighting
zinit light jeffreytse/zsh-vi-mode
zinit light skywind3000/z.lua
# p10k
zinit ice depth=1; zinit light romkatv/powerlevel10k
# 
zinit ice lucid wait'0'
zinit light joshskidmore/zsh-fzf-history-search

# History settings so autosuggestions/history search stay in sync across terminals
HISTFILE=$HOME/.zsh_history
HISTSIZE=100000
SAVEHIST=100000
setopt APPEND_HISTORY          # only append to history file
setopt INC_APPEND_HISTORY      # write each command immediately
setopt SHARE_HISTORY           # merge history from all sessions
setopt HIST_FCNTL_LOCK         # guard concurrent writes
setopt HIST_IGNORE_ALL_DUPS
setopt HIST_REDUCE_BLANKS

# 解决 zsh-vi-mode 中 history 上下键冲突（需在 zvm_init 之后绑定）
_dotfiles_zvm_after_init() {
  zvm_bindkey vicmd '^[[A' history-search-backward
  zvm_bindkey viins '^[[A' history-search-backward
  zvm_bindkey vicmd '^[[B' history-search-forward
  zvm_bindkey viins '^[[B' history-search-forward
}
zvm_after_init_commands+=(_dotfiles_zvm_after_init)

# 用 nvim 编辑当前命令行（Ctrl-x Ctrl-e / vi 模式下按 v）
autoload -Uz edit-command-line
zle -N edit-command-line
bindkey '^X^E' edit-command-line
bindkey -M viins '^X^E' edit-command-line
bindkey -M vicmd 'v' edit-command-line

# >>> NVM >>>
export NVM_DIR="$HOME/.nvm"
if [ -s "/opt/homebrew/opt/nvm/nvm.sh" ]; then
  \. "/opt/homebrew/opt/nvm/nvm.sh"
elif [ -s "$NVM_DIR/nvm.sh" ]; then
  \. "$NVM_DIR/nvm.sh"
fi
# <<< NVM

# 将 ~/.cargo/bin 加入到 PATH
export PATH="$HOME/.cargo/bin:$PATH"


# To customize prompt, run `p10k configure` or edit ~/.p10k.zsh.
[[ ! -f ~/.p10k.zsh ]] || source ~/.p10k.zsh

# Conda initialize block


# Initialize Conda for Mac
if [ "$os" = "Mac" ]; then
    __conda_setup="$('/opt/homebrew/Caskroom/miniconda/base/bin/conda' 'shell.zsh' 'hook' 2> /dev/null)"
    if [ $? -eq 0 ]; then
        eval "$__conda_setup"
    else
        if [ -f "/opt/homebrew/Caskroom/miniconda/base/etc/profile.d/conda.sh" ]; then
# . "/opt/homebrew/Caskroom/miniconda/base/etc/profile.d/conda.sh"  # commented out by conda initialize
        else
# export PATH="/opt/homebrew/Caskroom/miniconda/base/bin:$PATH"  # commented out by conda initialize
        fi
    fi
    export GOPATH="$HOME/go"
    export GOROOT="/opt/homebrew/opt/go/libexec"
    export PATH=$PATH:$GOROOT/bin:$GOPATH/bin
    if [ -d "$HOME/go/bin" ] ; then
        export PATH="$HOME/go/bin:$PATH"
    fi
fi

# Initialize Conda for Linux
if [ "$os" = "Linux" ]; then
    __conda_setup="$("$HOME/miniconda3/bin/conda" 'shell.zsh' 'hook' 2> /dev/null)"
    if [ $? -eq 0 ]; then
        eval "$__conda_setup"
    else
        if [ -f "$HOME/miniconda3/etc/profile.d/conda.sh" ]; then
# . "$HOME/miniconda3/etc/profile.d/conda.sh"  # commented out by conda initialize
        else
            export PATH="$HOME/miniconda3/bin:$PATH"
        fi
    fi
fi


unset __conda_setup
# deno
export DENO_INSTALL="$HOME/.deno"
export PATH="$DENO_INSTALL/bin:$PATH"

#neovim 
export PATH="$HOME/.local/nvim/bin:${PATH}"

autoload -U add-zsh-hook

load-nvmrc() {
  command -v nvm >/dev/null 2>&1 || return 0

  local nvmrc_path nvm_version target_version current_version

  if (( $+functions[nvm_find_nvmrc] )); then
    nvmrc_path="$(nvm_find_nvmrc 2>/dev/null)"
  else
    nvmrc_path="$PWD/.nvmrc"
  fi

  [[ -n "$nvmrc_path" && -s "$nvmrc_path" ]] || return 0

  IFS= read -r nvm_version < "$nvmrc_path" || return 0
  nvm_version="${nvm_version%%#*}"
  nvm_version="${nvm_version#"${nvm_version%%[![:space:]]*}"}"
  nvm_version="${nvm_version%"${nvm_version##*[![:space:]]}"}"
  [[ -n "$nvm_version" ]] || return 0

  target_version="$(nvm version "$nvm_version" 2>/dev/null || true)"
  current_version="$(nvm current 2>/dev/null || true)"

  if [[ -z "$target_version" || "$target_version" == "N/A" ]]; then
    nvm use "$nvm_version"
  elif [[ "$current_version" != "$target_version" ]]; then
    nvm use --silent "$nvm_version"
  fi
}
add-zsh-hook chpwd load-nvmrc
load-nvmrc


add_to_pythonpath() {
    # 获取当前目录
    local dir="$PWD"
    # 检查PYTHONPATH是否已经包含当前目录
    if [[ ":$PYTHONPATH:" != *":$dir:"* ]]; then
        # 如果不包含，将其添加到PYTHONPATH
        export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$dir"
        echo "Added $dir to PYTHONPATH."
    else
        echo "$dir is already in PYTHONPATH."
    fi
}
alias addpy='add_to_pythonpath'

# 保留 Ghostty shell integration 注入的 ssh wrapper。
if (( $+functions[ssh] )) && (( ! $+functions[_dotfiles_ssh_original] )) && [[ ${functions[ssh]} != *"_dotfiles_ssh_original"* ]]; then
  functions -c ssh _dotfiles_ssh_original
fi

ssh() {
  # 如果是在 tmux 里面我们将机器的名字作为当前window的名字
  if [[ -n $TMUX && $# -gt 0 ]]; then
    echo "in tmux"
    tmux rename-window "$(basename "$1")"
  fi
  if [[ $1 == gpu-* ]]; then
    echo "connecting to gpu using tssh"
    tssh "${1#ssh-}" "${@:2}"
  elif (( $+functions[_dotfiles_ssh_original] )); then
    _dotfiles_ssh_original "$@"
  else
    command ssh "$@"
  fi
}

compctl -K _ssh ssh

# go bin path
export PATH="$PATH:$HOME/go/bin"

# 设置一些 myuid 和 mygid
export MY_UID=$(id -u)
export MY_GID=$(id -g)
export PATH="/opt/homebrew/opt/curl/bin:$PATH"


# .local bin
export PATH="$HOME/.local/bin:$PATH"

# ftf 检查 $HOME/.fzf.zsh 文件是否存在，如果存在则加载
if [ -f "$HOME/.fzf.zsh" ]; then
    source "$HOME/.fzf.zsh"
fi


# 检查本地是否有 .local.zsh.rc 文件，如果有则加载
if [ -f "$HOME/.local.zsh.rc" ]; then
    source "$HOME/.local.zsh.rc"
fi

# 如果安装了 fzf，我们激活它，fzf 是用来做模糊搜索的
if command -v fzf >/dev/null 2>&1; then
    source <(fzf --zsh)
    # 你可以在这里添加更多 fzf 的配置 开启 preview 功能
    export FZF_DEFAULT_OPTS='--height 90% --layout=reverse --border --preview="bat --style=numbers --color=always {}" --preview-window=right:60%:wrap'
fi

# pnpm
export PNPM_HOME="$HOME/Library/pnpm"
case ":$PATH:" in
  *":$PNPM_HOME:"*) ;;
  *) export PATH="$PNPM_HOME:$PATH" ;;
esac
# pnpm end

# >>> My Lias >>>
alias python="python3"
if command -v exa &> /dev/null; then
    alias ls="exa -a"
fi
if command -v eza &> /dev/null; then
    alias ls="eza -a"
fi
if command -v rg &> /dev/null; then
    alias grep="rg"
fi
if command -v nvim &> /dev/null; then
    alias vim="nvim"
fi
# <<< Alias

_dotfiles_agent_editor="$HOME/.local/bin/nvim-agent"
if [ -x "$_dotfiles_agent_editor" ]; then
  export EDITOR="$_dotfiles_agent_editor"
  export VISUAL="$_dotfiles_agent_editor"
  export ZVM_VI_EDITOR="$_dotfiles_agent_editor"
elif command -v nvim &>/dev/null; then
  export EDITOR="nvim"
  export VISUAL="nvim"
  export ZVM_VI_EDITOR="nvim"
else
  export EDITOR="vim"
  export VISUAL="vim"
  export ZVM_VI_EDITOR="vim"
fi
unset _dotfiles_agent_editor

export HOSTNAME=$(hostname)

if [ -s "/opt/homebrew/opt/nvm/etc/bash_completion.d/nvm" ]; then
  \. "/opt/homebrew/opt/nvm/etc/bash_completion.d/nvm"
elif [ -s "$NVM_DIR/bash_completion" ]; then
  \. "$NVM_DIR/bash_completion"
fi

export LESS='-R'

# Locale: prefer English for terminal apps (e.g. lazygit)
if command -v locale >/dev/null 2>&1; then
  if locale -a 2>/dev/null | grep -qi '^en_US\.utf-8$'; then
    export LANG='en_US.UTF-8'
  elif locale -a 2>/dev/null | grep -qi '^C\.utf-8$'; then
    export LANG='C.UTF-8'
  else
    export LANG='C'
  fi
else
  export LANG='en_US.UTF-8'
fi

if command -v wt >/dev/null 2>&1; then eval "$(command wt config shell init zsh)"; fi

# >>> otty shell integration >>>
# Added by Otty — toggle in Settings > Shell > Shell Integration.
# Inert unless launched by Otty (it sets $OTTY_SHELL_INTEGRATION).
if [ -n "$OTTY_SHELL_INTEGRATION" ] && [ -r "$OTTY_SHELL_INTEGRATION/otty-integration.zsh" ]; then
  . "$OTTY_SHELL_INTEGRATION/otty-integration.zsh"
fi
# <<< otty shell integration <<<

# >>> grok installer >>>
export PATH="$HOME/.grok/bin:$PATH"
fpath=(~/.grok/completions/zsh $fpath)
autoload -Uz compinit && compinit -C
# <<< grok installer <<<


# Added by Antigravity CLI installer
export PATH="/Users/zhiwen.wang/.local/bin:$PATH"

# Select a path and copy/open it. Use -a/-r/-f for absolute/relative/Finder copy.
cpf() {
  local path_actions="$HOME/GitHubRepos/dotfiles/tmux/path-actions.sh"
  if [[ ! -x "$path_actions" ]]; then
    print -u2 "cpf: path action helper is not executable: $path_actions"
    return 1
  fi
  "$path_actions" --cwd "$PWD" "$@"
}

# Resume Codex sessions from this project, the latest session, or all projects.
cr() {
  command codex resume "$@"
}

crl() {
  command codex resume --last "$@"
}

cra() {
  command codex resume --all "$@"
}

# Back up tmux-resurrect state and close all tmux sessions after confirmation.
tmux-reset() {
  local reset_helper="$HOME/GitHubRepos/dotfiles/tmux/reset-state.sh"
  if [[ ! -x "$reset_helper" ]]; then
    print -u2 "tmux-reset: reset helper is not executable: $reset_helper"
    return 1
  fi
  "$reset_helper" "$@"
}

# Pi (pi.dev): extend prompt cache retention (1h Anthropic / 24h OpenAI)
export PI_CACHE_RETENTION=long

# tmux command navigation and last-output copy.
if [[ -n $TMUX && -r "$HOME/GitHubRepos/dotfiles/tmux/command-marks.zsh" ]]; then
  source "$HOME/GitHubRepos/dotfiles/tmux/command-marks.zsh"
fi
