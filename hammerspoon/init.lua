require("hs.ipc")

local edit_anywhere = require("edit_anywhere")
edit_anywhere.start()
require("task_board").start()
require("agent_preview").start()
require("scratchpad").start()
require("remote_image_paste").start()

require("ghostty_layout").start()
require("theme_sync").start()

local local_init = hs.configdir .. "/local_init.lua"
if hs.fs.attributes(local_init, "mode") == "file" then
  dofile(local_init)
end

hs.autoLaunch(true)

return edit_anywhere
