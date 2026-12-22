-- lane screens (2026-11-17): CPS-A words 1 to 3 (scroll map bases), 17 (layer enable), CPS-B word 19 (layer control) and the game mode, at each frame where one of them changes. Route replay as scr_cap.lua (SC_HP schedule). MAME only.
local m = manager.machine
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("SC_OUT"))
local names = {}
for n in assert(os.getenv("SC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end assert(fields[i]) end
local steps, last = {}, nil
for l in io.lines(assert(os.getenv("SC_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else last = tonumber(l:match("^last (%d+)") or "") or last end
end
if os.getenv("SC_LAST") then last = tonumber(os.getenv("SC_LAST")) end
local hp = {}
for e in (os.getenv("SC_HP") or ""):gmatch("[^,]+") do local a, b, c = e:match("(%d+):(%d+):(%d+)"); hp[#hp + 1] = { tonumber(a), tonumber(b), tonumber(c) } end
local ra, rb = m.memory.shares[":cps_a_regs"], m.memory.shares[":cps_b_regs"]
local f = assert(io.open(out .. "/regs.txt", "w"))
local frame, f8, prev = 0, nil, ""
local nl = string.char(10)
regs_cap = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  local mode = prog:read_u16(0xff4104)
  if mode == 8 and not f8 then f8 = frame end
  if mode == 8 and f8 then for _, h in ipairs(hp) do if frame - f8 >= h[1] then for _, off in ipairs({ 0x270, 0x27a }) do prog:write_u16(0xff3000 + h[2] * 0x400 + off, h[3]) end end end end
  local s = string.format("mode %d map %04x %04x %04x en %04x lc %04x", mode, ra:read_u16(2), ra:read_u16(4), ra:read_u16(6), ra:read_u16(34), rb:read_u16(38))
  if s ~= prev then f:write(frame, " ", s, nl); prev = s end
  if frame >= last then f:close(); manager.machine:exit() end
end)
