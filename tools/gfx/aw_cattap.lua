-- artwalk: log the animation list cursor of the four character structs (+0x34, the address of the entry now playing, written by the player at 0x1dfc),
-- the game mode word (0xff4104) on change, and the ids (+0x52) every 30 frames. Evidence tool, MAME only.
-- Env: CT_OUT file, CT_LAST frame cap; route input as tools/gfx/aw_ftap.lua. Output "C frame k off data16" (off 34 = high half, 36 = low half), "M frame mode", "S frame k id".
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local out = assert(io.open(assert(os.getenv("CT_OUT")), "w"))
local last = tonumber(os.getenv("CT_LAST") or "3000")
local frame = 0
taps = {}
for k = 0, 3 do
  local base = 0xff3000 + k * 0x400
  taps[#taps + 1] = prog:install_write_tap(base + 0x34, base + 0x37, "c" .. k, function(off, d, mask)
    out:write(string.format("C %d %d %x %x %x\n", frame, k, off - base, d & 0xffff, mask & 0xffff))
  end)
end
local route = os.getenv("CPS2SAT_ROUTE")
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(route) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
local lastmode = -1
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  local md = prog:read_u16(0xff4104)
  if md ~= lastmode then out:write(string.format("M %d %d\n", frame, md)); lastmode = md end
  if frame % 30 == 0 then
    for k = 0, 3 do
      local b = 0xff3000 + k * 0x400
      out:write(string.format("S %d %d %x %x %x %x\n", frame, k, prog:read_u16(b + 0x52), prog:read_u8(b + 0x60), prog:read_u8(b + 0x61), prog:read_u16(b + 0x2d0)))
    end
  end
  if frame >= last then out:close(); m:exit() end
end)
