-- Sync tmux, live Neovim servers, and btop whenever macOS switches Light/Dark
-- (whether triggered manually, via Control Center, or automatic sunset/sunrise).

local M = {}

local HOME = assert(os.getenv("HOME"), "HOME is required")
local SYNC_SCRIPT = HOME .. "/GitHubRepos/dotfiles/scripts/theme-mode.sh"

function M.sync()
  if M.task and M.task:isRunning() then return end
  M.task = hs.task.new("/bin/bash", nil, { SYNC_SCRIPT, "sync" })
  if M.task then M.task:start() end
end

function M.start()
  if M.watcher then return end
  M.watcher = hs.distributednotifications.new(function()
    if M.timer then M.timer:stop() end
    M.timer = hs.timer.doAfter(0.15, M.sync)
  end, "AppleInterfaceThemeChangedNotification")
  M.watcher:start()
end

return M
