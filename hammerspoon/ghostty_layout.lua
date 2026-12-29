local M = {}
local function targetFrame(spec)
  if spec.screen then
    local f = spec.screen:frame()
    local x = math.floor(f.x + f.w * (spec.x or 0) + 0.5)
    local right = math.floor(f.x + f.w * ((spec.x or 0) + (spec.w or 1)) + 0.5)
    return {x = x, y = f.y, w = right - x, h = f.h}
  end
  return spec:frame()
end

local function layout(screens)
  local inside, dell, portrait
  local external = {}
  for _, screen in ipairs(screens) do
    local name = screen:name()
    if screen:getUUID() == "37D8832A-2D66-02CA-B9F7-8F30A301B230" or name == "Built-in Retina Display" then
      inside = screen
    else
      table.insert(external, screen)
      if name == "DELL U2723QX" then dell = screen end
      if name == "T270LG" then portrait = screen end
    end
  end
  if inside and #external == 0 then
    return "laptop", {main = inside, kite = inside}
  end
  if #external == 2 and dell and portrait then
    if inside then
      return "office", {main = dell, kite = inside, side = portrait}
    end
    return "office", {
      main = {screen = dell, x = 0, w = 0.68},
      kite = {screen = dell, x = 0.68, w = 0.32},
      side = portrait,
    }
  end
  if not inside and #external == 2 then
    table.sort(external, function(a, b) return a:fullFrame().y < b:fullFrame().y end)
    local top, bottom = external[1]:fullFrame(), external[2]:fullFrame()
    if top.y + top.h <= bottom.y + 1 then
      return "home", {
        main = {screen = external[1], x = 0, w = 0.68},
        kite = {screen = external[1], x = 0.68, w = 0.32},
        side = external[2],
      }
    end
  end
end

function M.apply(request)
  local mode, targets = layout(hs.screen.allScreens())
  if not mode or (request and request ~= mode) then
    return nil, "显示器与所选布局不匹配"
  end
  local app = hs.application.get("com.mitchellh.ghostty")
  if not app then return nil, "Ghostty 尚未运行" end
  local script = hs.configdir .. "/ghostty_layout_windows.py"
  local output, ok = hs.execute(string.format('/usr/bin/python3 "%s" %s', script, mode))
  if not ok then return nil, output end
  local ids = hs.json.decode(output)
  local windows = {}
  for _, key in ipairs({"side", "kite", "main"}) do
    local screen = targets[key]
    if screen then
      local wid = ids[key]
      local tab = 'selected tab of (first window whose id is "' .. wid .. '")'
      local prefix = 'tell application "Ghostty" to '
      local okRead, original = hs.osascript.applescript(prefix .. 'get name override of ' .. tab)
      if not okRead then return nil, "无法读取 Ghostty 标签 " .. key end
      local marker = "ghostty-layout-" .. wid
      local function setTitle(title)
        local escaped = title:gsub('\\', '\\\\'):gsub('"', '\\"')
        return hs.osascript.applescript(prefix .. 'set name override of ' .. tab .. ' to "' .. escaped .. '"')
      end
      if not setTitle(marker) then return nil, "无法识别 Ghostty 窗口 " .. key end
      local found
      for attempt = 1, 10 do
        for _, window in ipairs(app:allWindows()) do
          if window:title() == marker then found = window; break end
        end
        if found then break end
        hs.timer.usleep(20000)
      end
      if not setTitle(type(original) == "string" and original or "") then
        return nil, "无法还原 Ghostty 标签 " .. key
      end
      if not found then return nil, "找不到 Ghostty 窗口 " .. key end
      if found:isMinimized() then found:unminimize() end
      local target = targetFrame(screen)
      for attempt = 1, 3 do
        found:setFrame(target, 0)
        local frame = found:frame()
        if math.abs(frame.x-target.x) <= 2 and math.abs(frame.y-target.y) <= 2
            and math.abs(frame.w-target.w) <= 2 and math.abs(frame.h-target.h) <= 2 then break end
        if attempt == 3 then return nil, "窗口尺寸尚未就绪 " .. key end
        hs.timer.usleep(100000)
      end
      windows[key] = found
    end
  end
  if mode == "laptop" and windows.main then
    windows.main:raise()
  end
  return mode
end

function M.start()
  if M.watcher then return end
  local function schedule()
    if M.pending then M.pending:stop() end
    local attempts = 0
    local function applyWhenReady()
      attempts = attempts + 1
      local _, err = M.apply()
      if err and attempts < 3 then
        M.pending = hs.timer.doAfter(3 * attempts, applyWhenReady)
      elseif err then
        hs.printf("Ghostty layout: %s", err)
      end
    end
    M.pending = hs.timer.doAfter(2, applyWhenReady)
  end
  M.watcher = hs.screen.watcher.new(schedule):start()
  schedule()
end

return M
