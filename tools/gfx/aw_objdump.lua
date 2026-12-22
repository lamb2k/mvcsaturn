-- artwalk: at chosen frames dump object RAM (0x700000..0x70ffff) and the four character structs' frame pointers. Evidence tool, MAME only.
-- Env: OD_DIR output dir, OD_FRAMES comma list, route input as tools/gfx/aw_ftap.lua.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local dir = assert(os.getenv("OD_DIR"))
local want = {}
local lastf = 0
for f in os.getenv("OD_FRAMES"):gmatch("%d+") do want[tonumber(f)] = true; if tonumber(f) > lastf then lastf = tonumber(f) end end
local frame = 0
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
  if want[frame] then
    local o = assert(io.open(string.format("%s/obj_%d.txt", dir, frame), "w"))
    local t = {}
    for a = 0x700000, 0x70ffff, 2 do t[#t + 1] = string.format("%04x", prog:read_u16(a)) end
    o:write(table.concat(t, " "), "\n")
    for k = 0, 3 do
      local b = 0xff3000 + k * 0x400
      o:write(string.format("S %d %08x %04x %04x %04x %02x %02x\n", k, prog:read_u32(b + 0x40), prog:read_u16(b + 0xc), prog:read_u16(b + 0x10), prog:read_u16(b + 0x52), prog:read_u8(b + 0x46), prog:read_u8(b + 0x47)))
    end
    o:close()
  end
  if frame >= lastf then m:exit() end
end)
