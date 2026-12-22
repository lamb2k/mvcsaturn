-- artwalk: log writes to the animation state of the four character structs (0xff3000 + k*0x400): the frame pointer (+0x40), the list
-- cursor and table pointer (+0x34, +0x38) and the id (+0x52), with the writer pc. Evidence tool, MAME only.
-- Env: FT_OUT file, FT_LAST frame cap; route input as tools/wtap.lua (CPS2SAT_ROUTE, CPS2SAT_ROUTE_BITS).
-- Output "T frame pc slot offset value16" (W frame pointer half, A cursor/table half, I id).
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local out = assert(io.open(assert(os.getenv("FT_OUT")), "w"))
local last = tonumber(os.getenv("FT_LAST") or "3000")
local frame = 0
taps = {}
local function tap(lo, hi, name, tag, base, k)
  taps[#taps + 1] = prog:install_write_tap(lo, hi, name, function(off, d, mask)
    out:write(string.format("%s %d %x %d %x %x\n", tag, frame, cpu.state["CURPC"].value, k, off - base, d & 0xffff))
  end)
end
for k = 0, 3 do
  local base = 0xff3000 + k * 0x400
  tap(base + 0x40, base + 0x43, "f" .. k, "W", base, k)
  tap(base + 0x34, base + 0x3b, "a" .. k, "A", base, k)
  tap(base + 0x52, base + 0x53, "i" .. k, "I", base, k)
end
local route = os.getenv("CPS2SAT_ROUTE")
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(route) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame >= last then out:close(); m:exit() end
end)
