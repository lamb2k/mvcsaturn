-- effects lane: discovery of the game object pool. Taps the entry of the animation player (0x1dd8, object in A6) and records every distinct A6 with the
-- bytes +0x40 (frame ptr), +0x34 (cursor), +0x52, +0x53, first and last frame seen and the call count. MAME only, evidence tool, outputs stay outside git.
-- Env: EF_OUT file, EF_LAST frame; route input as tools/gfx/dh_tap.lua.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local out = assert(io.open(assert(os.getenv("EF_OUT")), "w"))
local last = tonumber(os.getenv("EF_LAST") or "4000")
local frame = 0
local a6 = cpu.state["A6"]
local rec = {}
local a0 = cpu.state["A0"]
local drec = {}
taps = {}
taps[2] = ops:install_read_tap(0x24a08, 0x24a09, "ef_dr", function(o, d, mk)
  local a = a0.value
  local r = drec[a]
  if not r then r = {n = 0, first = frame, fps = {}, nfp = 0}; drec[a] = r end
  r.n = r.n + 1; r.last = frame
  r.fp = prog:read_u32(a + 0x40); r.cur = prog:read_u32(a + 0x34); r.tab = prog:read_u32(a + 0x38); r.id = prog:read_u16(a + 0x52); r.fl = prog:read_u16(a + 0x50)
  if not r.fps[r.fp] then r.fps[r.fp] = true; r.nfp = r.nfp + 1 end
  r.mode = prog:read_u16(0xff4104)
end)
taps[1] = ops:install_read_tap(0x1dd8, 0x1dd9, "ef_pl", function(o, d, mk)
  local a = a6.value
  local r = rec[a]
  if not r then r = {n = 0, first = frame}; rec[a] = r end
  r.n = r.n + 1; r.last = frame
  r.fp = prog:read_u32(a + 0x40); r.cur = prog:read_u32(a + 0x34); r.id = prog:read_u16(a + 0x52); r.fl = prog:read_u16(a + 0x50)
  r.mode = prog:read_u16(0xff4104)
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
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame >= last then
    for a, r in pairs(rec) do out:write(string.format("%06x n %d first %d last %d id %04x fl %04x fp %08x cur %08x mode %04x\n", a, r.n, r.first, r.last, r.id, r.fl, r.fp, r.cur, r.mode)) end
    for a, r in pairs(drec) do out:write(string.format("D %06x n %d first %d last %d id %04x fl %04x fp %08x cur %08x tab %08x nfp %d mode %04x\n", a, r.n, r.first, r.last, r.id, r.fl, r.fp, r.cur, r.tab, r.nfp, r.mode)) end
    out:close(); m:exit()
  end
end)
