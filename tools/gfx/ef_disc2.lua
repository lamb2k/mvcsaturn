-- effects lane: who writes the cursor (+0x34), table (+0x38), tick counter (+0x3e) and frame pointer (+0x40) of the objects in the 0xff5000..0xff6300 pool (stride 0x70)?
-- Records distinct writer pcs per offset. MAME only, outputs outside git. Env EF_OUT, EF_LAST, route as dh_tap.lua.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local out = assert(io.open(assert(os.getenv("EF_OUT")), "w"))
local last = tonumber(os.getenv("EF_LAST") or "4000")
local lo = tonumber(os.getenv("EF_LO") or "ff5000", 16)
local hi = tonumber(os.getenv("EF_HI") or "ff6301", 16)
local stride = tonumber(os.getenv("EF_STRIDE") or "70", 16)
local frame = 0
local pc = cpu.state["PC"]
local w = {}
taps = {}
taps[1] = prog:install_write_tap(lo, hi, "ef_w", function(o, d, mk)
  local off = (o - lo) % stride
  if off == 0x34 or off == 0x38 or off == 0x3e or off == 0x40 or off == 0x3c then
    local k = string.format("%x off %x", pc.value, off)
    w[k] = (w[k] or 0) + 1
  end
end)
local route = os.getenv("CPS2SAT_ROUTE")
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(route) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local s = steps[frame]
  if s then for i, f in ipairs(fields) do if s & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame >= last then
    for k, n in pairs(w) do out:write(k, " ", n, "\n") end
    out:close(); m:exit()
  end
end)
