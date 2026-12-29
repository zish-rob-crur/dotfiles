#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SKILL_DIR="$(cd -P -- "${SCRIPT_DIR}/.." && pwd -P)"
DEFAULT_DOTFILES_REPO="$(cd -P -- "${SKILL_DIR}/../../.." && pwd -P)"

MODE="update"
DRY_RUN=0
SKIP_BREW=1
DOTFILES_REPO="${DOTFILES_REPO:-$DEFAULT_DOTFILES_REPO}"
DOTFILES_REMOTE="${DOTFILES_REMOTE:-git@github.com:zish-rob-crur/dotfiles.git}"
ASTRO_REPO="${ASTRO_REPO:-$HOME/GitHubRepos/zish-rob-crur/AstroNvim}"
ASTRO_REMOTE="${ASTRO_REMOTE:-https://github.com/zish-rob-crur/AstroNvim.git}"
TPM_DIR="${TPM_DIR:-$HOME/.tmux/plugins/tpm}"

usage() {
  cat <<'EOF'
Usage:
  bootstrap_dotfiles.sh [--mode init|update] [--dry-run] [--with-brew|--skip-brew]
                        [--dotfiles-repo PATH] [--dotfiles-remote URL]
                        [--astro-repo PATH] [--astro-remote URL]
                        [--tpm-dir PATH]
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --mode)
      MODE="${2:-}"
      shift 2
      ;;
    --mode=*)
      MODE="${1#*=}"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --skip-brew)
      SKIP_BREW=1
      shift
      ;;
    --with-brew)
      SKIP_BREW=0
      shift
      ;;
    --dotfiles-repo)
      DOTFILES_REPO="${2:-}"
      shift 2
      ;;
    --dotfiles-remote)
      DOTFILES_REMOTE="${2:-}"
      shift 2
      ;;
    --astro-repo)
      ASTRO_REPO="${2:-}"
      shift 2
      ;;
    --astro-remote)
      ASTRO_REMOTE="${2:-}"
      shift 2
      ;;
    --tpm-dir)
      TPM_DIR="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Unknown argument: %s\n\n' "$1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

args=(--mode "$MODE")
(( DRY_RUN )) && args+=(--dry-run)
(( SKIP_BREW )) && args+=(--skip-brew)

export DOTFILES_REPO DOTFILES_REMOTE ASTRO_REPO ASTRO_REMOTE TPM_DIR
exec "${DEFAULT_DOTFILES_REPO}/scripts/bootstrap_dotfiles.sh" "${args[@]}"
