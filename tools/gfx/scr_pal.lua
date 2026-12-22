-- lane screens (2026-11-17): MAME palette and snapshot around a frame window. Replays a route (pad input only), and for frames SC_FROM..SC_TO writes SC_OUT/pal_<frame>.txt (the CPS palette words as the game wrote them at the palette base register, 3072 words: sprites, scroll 1, 2, 3; the register word and mode) and a snapshot.
-- env: SC_OUT, SC_ROUTE, SC_BITS, SC_FROM, SC_TO. Evidence tool, MAME only.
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
local gfx = m.memory.shares[":gfxram"]
local ra = m.memory.shares[":cps_a_regs"]
local picks = {}   -- DIAGNOSTIC: SC_PICKS="a,b,c,d" character pick bytes in mode 4 from frame 2000 (as scr_cap.lua), SC_HP="offset:struct:hp,..." hit point schedule from the first mode 8 frame (as scr_cap.lua)
for v in (os.getenv("SC_PICKS") or ""):gmatch("[^,]+") do picks[#picks + 1] = tonumber(v) end
local hp = {}
for e in (os.getenv("SC_HP") or ""):gmatch("[^,]+") do local a, b, c = e:match("(%d+):(%d+):(%d+)"); hp[#hp + 1] = { tonumber(a), tonumber(b), tonumber(c) } end
local frame, f8 = 0, nil
sc_pal = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  local mode = prog:read_u16(0xff4104)
  if #picks == 4 and mode == 4 and frame >= 2000 and frame % 60 == 0 then for i = 1, 4 do prog:write_u8(0xff40b1 + 2 * (i - 1), picks[i]) end end
  if mode == 8 and not f8 then f8 = frame end
  if mode == 8 and f8 then for _, h in ipairs(hp) do if frame - f8 >= h[1] then for _, off in ipairs({ 0x270, 0x27a }) do prog:write_u16(0xff3000 + h[2] * 0x400 + off, h[3]) end end end end
  if frame >= from and frame <= to then
    local base = (ra:read_u16(0x0a) << 8) & 0x3ffff
    local f = assert(io.open(string.format("%s/pal_%05d.txt", out, frame), "w"))
    f:write(string.format("mode %d base %04x\n", prog:read_u16(0xff4104), ra:read_u16(0x0a)))
    local t = {}
    for i = 0, 3071 do t[#t + 1] = string.format("%04x", gfx:read_u16(base + 2 * i)) end
    f:write(table.concat(t, " "), "\n"); f:close()
    screen:snapshot(string.format("f_%05d.png", frame))
  end
  if frame >= to then manager.machine:exit() end
end)
