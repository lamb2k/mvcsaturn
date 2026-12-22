-- MvC runtime lane: where the level 4 (raster) and level 2 (vblank) interrupts land on the screen. One line per entry:
-- "V k frame vpos hpos" (level 2, 0x54a via vector pc 0x68) and "R4 k frame vpos hpos reg" (level 4, handler 0x564, reg = CPS-B word 0x804150, the line the game programs),
-- k = vblank interrupts taken so far. Env: RL_OUT, RL_FROM (first frame to log), RL_LAST (stop after this frame), CPS2SAT_ROUTE + CPS2SAT_ROUTE_BITS (route input as golden.lua).
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local scr = m.screens[":screen"]
local out = assert(io.open(assert(os.getenv("RL_OUT")), "w"))
local from = tonumber(os.getenv("RL_FROM") or "0")
local rlast = tonumber(os.getenv("RL_LAST") or "0")
local k, frame = 0, 0
-- this MAME build has no screen vpos(): line = 262 - (time until the next line 0) / (64 us a line); MAME starts a frame at the vblank start (line 240)
local function ln() return (262 - scr:time_until_pos(0, 0) / 6.4e-5) % 262 end
taps = {}
taps[1] = ops:install_read_tap(0x54a, 0x54b, "v", function(off, d, mask)
  if cpu.state["PC"].value ~= 0x68 then return end
  k = k + 1
  if frame >= from then
    local ok, e = pcall(function() out:write(string.format("V %d %d %.2f\n", k, frame, ln())) end)
    if not ok then out:write("ERR " .. tostring(e) .. "\n") end
  end
end)
taps[2] = ops:install_read_tap(0x564, 0x565, "r4", function(off, d, mask)
  if cpu.state["PC"].value ~= 0x70 then return end
  if frame >= from then
    local ok, e = pcall(function() out:write(string.format("R4 %d %d %.2f %x\n", k, frame, ln(), prog:read_u16(0x804150))) end)
    if not ok then out:write("ERR " .. tostring(e) .. "\n") end
  end
end)
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(assert(os.getenv("CPS2SAT_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) end
end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  if frame % 10 == 0 then out:write('F ' .. frame .. ' k ' .. k .. '\n') end
  local w = steps[frame]
  if w then
    for i, f in ipairs(fields) do
      if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end
    end
  end
  if rlast > 0 and frame >= rlast then out:close(); m:exit() end
end)
