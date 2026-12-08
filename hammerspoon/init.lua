require("hs.ipc")

local edit_anywhere = require("edit_anywhere")
edit_anywhere.start()
require("task_board").start()
require("agent_preview").start()
require("scratchpad").start()
require("remote_image_paste").start()

require("ghostty_layout").start()
require("theme_sync").start()

hs.autoLaunch(true)

return edit_anywhere
