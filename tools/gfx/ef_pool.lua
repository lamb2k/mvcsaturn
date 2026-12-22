-- effects lane: which field tells a live effect object from a free slot? At every 5th picture boundary dump the first 0x10 bytes and bytes 0x40..0x4f of every slot of the three effect pools
-- (0xff4e2a.. stride 0x70 x 46, 0xff7e5a.. stride 0xd0 x 30, 0xffb9aa.. stride 0xd0 x 37 from the census) with a drawn flag (entered by the draw dispatcher 0x24a08 since the last boundary). Evidence only.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local out = assert(io.open(assert(os.getenv("EF_OUT")), "w"))
local last = tonumber(os.getenv("EF_LAST") or "4000")
local POOLS = { {0xff4e2a, 0x70, 46}, {0xff7e5a, 0xd0, 30}, {0xffb9aa, 0xd0, 37} }
local a0 = cpu.state["A0"]
local drawn = {}
local frame, flips = 0, 0
taps = {}
taps[1] = ops:install_read_tap(0x24a08, 0x24a09, "ep_dr", function(o, d, mk) drawn[a0.value] = true end)
taps[2] = prog:install_write_tap(0x8040e0, 0x8040e1, "ep_bank", function(o, d, mk)
  flips = flips + 1
  if flips % 5 == 0 and prog:read_u16(0xff4104) == 8 then
    for pi, P in ipairs(POOLS) do
      for i = 0, P[3] - 1 do
        local a = P[1] + i * P[2]
        local t = {pi, drawn[a] and 1 or 0}
        for o = 0, 14, 2 do t[#t + 1] = string.format("%04x", prog:read_u16(a + o)) end
        for o = 0x40, 0x4e, 2 do t[#t + 1] = string.format("%04x", prog:read_u16(a + o)) end
        out:write(table.concat(t, " "), "\n")
      end
    end
  end
  drawn = {}
end)
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(os.getenv("CPS2SAT_ROUTE")) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame >= last then out:close(); m:exit() end
end)
