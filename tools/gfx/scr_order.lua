-- lane screens (2026-11-17): order of the game's writes to the object bank switch word (0x8040e0), the CPS-A palette base word (0x80410a) and its palette buffers (gfx RAM 0x914000 to 0x92ffff) around a frame window, with the scanline (screen vpos). MAME only.
-- env: SC_OUT, SC_ROUTE, SC_BITS, SC_FROM, SC_TO
local m = manager.machine
local screen = m.screens[":screen"]
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("SC_OUT"))
local from, to = tonumber(os.getenv("SC_FROM")), tonumber(os.getenv("SC_TO"))
local names = {}
for n in assert(os.getenv("SC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end assert(fields[i]) end
local steps, last = {}, nil
for l in io.lines(assert(os.getenv("SC_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else last = tonumber(l:match("^last (%d+)") or "") or last end
end
local nl = string.char(10)
local f = assert(io.open(out .. "/order.txt", "w"))
local frame = 0
local pw = { n = 0, first = 0, lastv = 0, lo = 0xffffff, hi = 0 }
local function flush_pw()
  if pw.n > 0 then f:write(string.format("%d palwrites %d from %06x to %06x first line %d last line %d%s", frame, pw.n, pw.lo, pw.hi, pw.first, pw.lastv, nl)) end
  pw = { n = 0, first = 0, lastv = 0, lo = 0xffffff, hi = 0 }
end
tx = prog:install_write_tap(0x804100, 0x80417f, "sc_regs", function(o, d, mk) if frame >= from and frame <= to then print("regw", frame, string.format("%x %x line %d", o, d, screen:vpos())) end return d end)
t1 = prog:install_write_tap(0x804000, 0x8040ff, "sc_bank", function(o, d, mk)
  if frame >= from and frame <= to then flush_pw(); f:write(string.format("%d bank switch %x word %04x at line %d%s", frame, o, d, screen:vpos(), nl)) end
  return d
end)
sc_ord = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  if frame >= from and frame <= to then flush_pw(); f:write(string.format("%d ---- mode %d%s", frame, prog:read_u16(0xff4104), nl)) end
  if frame >= to then f:close(); manager.machine:exit() end
end)
