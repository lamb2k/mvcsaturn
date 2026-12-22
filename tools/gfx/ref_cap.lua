-- artfit lane (2026-11-17): MAME reference frames for the Yaba stills of a chosen match. Replays a route (menu part, pad input only), and as DIAGNOSTIC memory writes (the same the Yaba harness makes)
-- holds the four pick bytes (0xff40b1/b3/b5/b7) while the game is in mode 4, writes hit points on a schedule once the fight has begun, and takes a snapshot every RC_STEP frames from RC_FROM on and at every mode change.
-- env: RC_OUT folder, RC_ROUTE route file, RC_BITS bit names, RC_PICKS "a,b,c,d" (game ids), RC_HP "offset:struct:hp,..." (frames after the first mode 8 frame), RC_STEP (default 30), RC_FROM (first frame to snapshot, default 0), RC_LAST (last frame)
local m = manager.machine
local screen = m.screens[":screen"]
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("RC_OUT"))
local step = tonumber(os.getenv("RC_STEP") or "30")
local from = tonumber(os.getenv("RC_FROM") or "0")
local lastf = tonumber(os.getenv("RC_LAST") or "9000")
local picks = {}
for v in (os.getenv("RC_PICKS") or ""):gmatch("%d+") do picks[#picks + 1] = tonumber(v) end
local hp = {}
for e in (os.getenv("RC_HP") or ""):gmatch("[^,]+") do local a, b, c = e:match("(%d+):(%d+):(%d+)"); hp[#hp + 1] = { tonumber(a), tonumber(b), tonumber(c), 0, e } end
local names = {}
for n in assert(os.getenv("RC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do
  for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end
  assert(fields[i], "no field " .. n)
end
local steps = {}
for l in io.lines(assert(os.getenv("RC_ROUTE"))) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
local frame, lastmode, f8 = 0, -1, nil
local log = assert(io.open(out .. "/ref.txt", "w"))
rc_cap = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  local mode = prog:read_u16(0xff4104)
  if mode == 4 and #picks == 4 then for i, off in ipairs({ 0xff40b1, 0xff40b3, 0xff40b5, 0xff40b7 }) do prog:write_u8(off, picks[i]) end end
  if mode == 8 and not f8 then f8 = frame end
  if f8 then for _, h in ipairs(hp) do if frame - f8 >= h[1] and h[4] < tonumber(os.getenv("RC_HPN") or "3") then h[4] = h[4] + 1; for _, o in ipairs({ 0x270, 0x27a }) do prog:write_u16(0xff3000 + h[2] * 0x400 + o, h[3]) end end end end
  local nm = mode ~= lastmode; lastmode = mode
  if frame >= from and (frame % step == 0 or nm) then
    screen:snapshot(string.format("ref_%05d.png", frame))
    log:write(string.format("%d %d %d %d,%d,%d,%d stage %d\n", frame, mode, f8 and (frame - f8) or -1, prog:read_u8(0xff40b1), prog:read_u8(0xff40b3), prog:read_u8(0xff40b5), prog:read_u8(0xff40b7), prog:read_u8(0xff4113)))
  end
  if frame >= lastf then log:close(); manager.machine:exit() end
end)
