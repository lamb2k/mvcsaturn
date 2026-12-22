-- fullart lane (2026-11-16): evidence for the HUD pull-in. Replays a route (as tools/routes/replay.lua) and every HC_STEP frames writes the visible CPS2 object list
-- (object RAM bank named by the object base register 0x8040e0, up to the end marker) with the game mode word, so the objects of the HUD and screen-fixed text can be told apart offline.
-- Also takes a MAME snapshot every HC_SNAP frames and at every mode change. Pad input only, nothing poked. Evidence tool, MAME only.
-- env: HC_OUT folder, HC_ROUTE route file, HC_BITS bit names (tools/routes/bits.txt), HC_STEP (default 4), HC_SNAP (default 0), HC_FROM first frame to dump (default 0)
local m = manager.machine
local screen = m.screens[":screen"]
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("HC_OUT"))
local step = tonumber(os.getenv("HC_STEP") or "4")
local snapn = tonumber(os.getenv("HC_SNAP") or "0")
local from = tonumber(os.getenv("HC_FROM") or "0")
local names = {}
for n in assert(os.getenv("HC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do
  for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end
  assert(fields[i], "no field " .. n)
end
local steps, last = {}, nil
for l in io.lines(assert(os.getenv("HC_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else last = tonumber(l:match("^last (%d+)") or "") or last end
end
local o1, o2 = m.memory.shares[":objram1"], m.memory.shares[":objram2"]
local f = assert(io.open(out .. "/objs.txt", "w"))
local nl = string.char(10)
local frame, lastmode = 0, -1
hud_cap = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  local mode = prog:read_u16(0xff4104)
  local newmode = mode ~= lastmode
  lastmode = mode
  if frame >= from and (frame % step == 0 or newmode) then
    local base = prog:read_u16(0xfff63e)   -- the game keeps the object base word here (0 or 0xffff); it copies it to 0x8040e0 each frame (configs/mvscur1.yaml). Which bank is on show is decided offline: both lists are written
    local ra = {}
    for a = 0x800100, 0x80013e, 2 do ra[#ra + 1] = string.format("%04x", prog:read_u16(a)) end   -- CPS-A registers (scroll positions are words 6 to 11)
    f:write(string.format("F %d %d %04x %s%s", frame, mode, base, table.concat(ra), nl))
    for bi, sh in ipairs({ o1, o2 }) do
      local t = {}
      for i = 0, 0x3ff do
        local a = i * 8
        local x, y, c, at = sh:read_u16(a), sh:read_u16(a + 2), sh:read_u16(a + 4), sh:read_u16(a + 6)
        if y >= 0x8000 or at >= 0xff00 then break end
        t[#t + 1] = string.format("%04x%04x%04x%04x", x, y, c, at)
      end
      f:write(table.concat(t, " "), nl)
    end
    if newmode or (snapn > 0 and frame % snapn == 0) then screen:snapshot(string.format("f_%05d.png", frame)) end
  end
  if frame >= last then f:close(); manager.machine:exit() end
end)
