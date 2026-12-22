-- lane screens (2026-11-17): CPS-A palette control register (0x804130) and palette base (0x80410a) per frame, with the game mode (0xff4104). Replays a route (pad input only, as common_cap.lua).
-- Writes SC_OUT/palctl.txt: "frame mode ctrl base" for every frame where mode, ctrl or base changed from the frame before. Evidence tool, MAME only.
-- env: SC_OUT folder, SC_ROUTE route file, SC_BITS bit names
local m = manager.machine
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("SC_OUT"))
local names = {}
for n in assert(os.getenv("SC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do
  for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end
  assert(fields[i], "no field " .. n)
end
local steps, last = {}, nil
for l in io.lines(assert(os.getenv("SC_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else last = tonumber(l:match("^last (%d+)") or "") or last end
end
local f = assert(io.open(out .. "/palctl.txt", "w"))
local frame, pm, pc, pb = 0, -1, -1, -1
sc_cap = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  local ra = m.memory.shares[":cps_a_regs"]
  local mode, ctrl, base = prog:read_u16(0xff4104), ra:read_u16(0x30), ra:read_u16(0x0a)
  if mode ~= pm or ctrl ~= pc or base ~= pb then f:write(string.format("%d %d %04x %04x\n", frame, mode, ctrl, base)); pm, pc, pb = mode, ctrl, base end
  if frame >= last then f:close(); manager.machine:exit() end
end)
