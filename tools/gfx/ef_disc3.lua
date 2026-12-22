-- effects lane discovery: raw bytes of one object (EF_ADDR) every frame in a frame window (EF_F0..EF_F1). Evidence tool.
local m = manager.machine
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(io.open(assert(os.getenv("EF_OUT")), "w"))
local f0, f1 = tonumber(os.getenv("EF_F0")), tonumber(os.getenv("EF_F1"))
local addr = tonumber(os.getenv("EF_ADDR"), 16)
local len = tonumber(os.getenv("EF_LEN") or "70", 16)
local frame = 0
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
  if frame >= f0 and frame <= f1 then
    local t = {string.format("%d", frame)}
    for o = 0, len - 1, 2 do t[#t + 1] = string.format("%04x", prog:read_u16(addr + o)) end
    out:write(table.concat(t, " "), "\n")
  end
  if frame >= f1 then out:close(); m:exit() end
end)
