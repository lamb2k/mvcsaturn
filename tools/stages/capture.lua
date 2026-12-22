-- stages lane capture (derived from tools/fit/probe.lua, same repo). Adds "cap" (full scroll-state dump + sprites-hidden still), per-frame register series.
-- fit lane probe: pad-driven MvC capture. Env: FIT_ROOT out dir, FIT_SEQ edge file, FIT_LAST frame count,
-- FIT_DUMP_FROM / FIT_DUMP_TO / FIT_DUMP_STEP object+palette dump window, FIT_SNAP_STEP stills.
-- Seq lines: "<frame> <port field name> <0|1>", "<frame> poke <hexaddr> <width 1|2> <value>" (DIAGNOSTIC),
-- "<frame> gfxram" (dump scroll VRAM + regs), "<frame> peek <hexaddr> <len>" (log RAM bytes).
local machine = manager.machine
local screen = machine.screens[":screen"]
local prog = machine.devices[":maincpu"].spaces["program"]
local root = os.getenv("FIT_ROOT")
local last = tonumber(os.getenv("FIT_LAST"))
local d_from = tonumber(os.getenv("FIT_DUMP_FROM") or "999999")
local d_to = tonumber(os.getenv("FIT_DUMP_TO") or "999999")
local d_step = tonumber(os.getenv("FIT_DUMP_STEP") or "1")
local snapstep = tonumber(os.getenv("FIT_SNAP_STEP") or "0")
local ports = { machine.ioport.ports[":IN0"].fields, machine.ioport.ports[":IN1"].fields, machine.ioport.ports[":IN2"].fields }
local function field(n) for _, p in ipairs(ports) do if p[n] then return p[n] end end end
local ev = {}
for line in io.lines(os.getenv("FIT_SEQ")) do
  local f, rest = line:match("^(%d+)%s+(.+)$")
  if f then ev[#ev+1] = {tonumber(f), rest} end
end
local bank = 0
local lastpal = ""
-- mash bot: seeded, closed-loop-free, real pad fields only. "mash <from> <to> <seed>"
local mash_from, mash_to, rng = 0, 0, 1
local function rnd(n) rng = (rng * 1103515245 + 12345) & 0x7fffffff; return ((rng >> 8) % n) + 1 end
local BTN = { "P1 Button 1", "P1 Button 2", "P1 Button 3", "P1 Button 4", "P1 Button 5", "P1 Button 6" }
local queue = {}   -- list of {dirs-set, buttons-set, hold frames}
local function setpad(d, b)
  for _, n in ipairs({ "P1 Left", "P1 Right", "P1 Up", "P1 Down" }) do field(n):set_value(d[n] and 1 or 0) end
  for _, n in ipairs(BTN) do field(n):set_value(b[n] and 1 or 0) end
end
local function plan()
  local fw, bk = "P1 Right", "P1 Left"
  if rnd(2) == 1 then fw, bk = bk, fw end
  local b = BTN[rnd(6)]
  local k = rnd(14)
  local q = {}
  local function add(d, bt, h) q[#q+1] = { d, bt or {}, h or 3 } end
  if k <= 3 then add({ [fw] = true }, {}, 20 + rnd(30))
  elseif k == 4 then add({ [bk] = true }, {}, 20 + rnd(30))
  elseif k == 5 then add({ ["P1 Up"] = true, [fw] = true }, {}, 30)
  elseif k == 6 then add({ ["P1 Up"] = true }, {}, 25)
  elseif k == 7 then add({ ["P1 Down"] = true }, { [b] = true }, 8)
  elseif k == 8 or k == 9 then add({}, { [b] = true }, 6)
  elseif k == 10 then add({ ["P1 Down"] = true }, {}); add({ ["P1 Down"] = true, [fw] = true }); add({ [fw] = true }, { [b] = true }, 6)
  elseif k == 11 then add({ ["P1 Down"] = true }, {}); add({ ["P1 Down"] = true, [bk] = true }); add({ [bk] = true }, { [b] = true }, 6)
  elseif k == 12 then add({ [fw] = true }, {}); add({ ["P1 Down"] = true }); add({ ["P1 Down"] = true, [fw] = true }, { [b] = true }, 6)
  elseif k == 13 then
    for i = 1, 2 do add({ ["P1 Down"] = true }, {}); add({ ["P1 Down"] = true, [fw] = true }); add({ [fw] = true }, {}) end
    add({ [fw] = true }, { [b] = true, [BTN[rnd(6)]] = true }, 6)
  else local i = rnd(3); add({}, { [BTN[i]] = true, [BTN[i + 3]] = true }, 6); add({ [fw] = true }, { [BTN[rnd(6)]] = true, [BTN[rnd(6)]] = true }, 6) end
  add({}, {}, 4)
  return q
end
tap = prog:install_write_tap(0x8040e0, 0x8040e1, "fit_bank", function(o, d, m) bank = d & 1 end)
local frame = 0
-- optional QSound register log: Z80 writes to 0xd000-0xd002 (data hi, data lo, address). Logged as "frame address data" for voice regs only.
local sc = nil
if os.getenv("FIT_SC") then
  sc = assert(io.open(root .. "/sc.txt", "w"))
  sctap = prog:install_write_tap(0x618000, 0x619fff, "fit_sc", function(o, d, m)
    sc:write(string.format("%d %x %x\n", frame, o, d)) end)
end
local qs, qlatch = nil, 0
if os.getenv("FIT_QS") then
  qs = assert(io.open(root .. "/qs.txt", "w"))
  local zs = machine.devices[":audiocpu"].spaces["program"]
  qtap = zs:install_write_tap(0xd000, 0xd002, "fit_qs", function(o, d, m)
    if o == 0xd000 then qlatch = (qlatch & 0x00ff) | ((d & 0xff) << 8)
    elseif o == 0xd001 then qlatch = (qlatch & 0xff00) | (d & 0xff)
    else qs:write(string.format("%d %x %x\n", frame, d & 0xff, qlatch)) end
  end)
end

-- sprites hidden: force the attribute word of every object entry to 0xff00 (list terminator) while hide is on. DIAGNOSTIC, render-only.
local hide = false
local function hide_entry0()
  for _, b in ipairs({ 0x700000, 0x708000 }) do prog:write_u16(b + 6, 0xff00); prog:write_u16(b + 2, 0x8000) end
end
htap = prog:install_write_tap(0x700000, 0x70ffff, "stg_hide", function(o, d, m)
  if hide and (o & 6) == 6 then return 0xff00 end
  if hide and (o & 6) == 2 then return d | 0x8000 end
  return d
end)
-- stages2 tracking (always on from frame STG_TAPFROM, set by capture.sh to 200 frames before the fight).
-- regw.txt: every change of a CPS-A (0x804100..0x80413f) or CPS-B (0x804140..0x80417f) register word, with the frame counter and the raster
--   line it was written at ("frame line addr data"). Frame counter n covers the beam from line ~240 of the previous picture to line 239 of picture n.
--   The CPS2 raster interrupt (CPS-B word 0x10, line V) rewrites scroll and layer registers mid frame; MAME draws a picture in partial updates:
--   rows 0..V-16 with the registers as they were when the interrupt fired, the rest with the registers at the end of the frame (measured, STAGES.md).
-- mapstat.txt: per frame, per 16 KB scroll RAM page: "frame page writes changed_words changed_entries" (map words the game actually changed).
-- codes.txt (at exit): per page the tile codes and palette groups ever written (the tile coverage a code table needs).
local tapfrom = tonumber(os.getenv("STG_TAPFROM") or "0")
local fs_env = tonumber(os.getenv("STG_FS") or "0")
local scene_end = nil   -- picture at which the fight scene ended (a scroll RAM page rewritten in full), pair recording stops there
local regw = assert(io.open(root .. "/regw.txt", "w"))
local lastreg = {}
local function rline()
  local ok, v = pcall(function()
    local sp = screen.scan_period; local n = math.floor(screen.frame_period / sp + 0.5)
    return string.format("%.1f", n - screen:time_until_pos(0) / sp)
  end)
  return ok and v or "-1"
end
tapa = prog:install_write_tap(0x804100, 0x80417f, "stg_regs", function(o, d, m)
  if frame >= tapfrom and m == 0xffff and lastreg[o] ~= d then
    lastreg[o] = d
    regw:write(string.format("%d %s %x %x\n", frame + 1, rline(), o, d))
  end
  return d
end)
local pw, pc, pe, ppair = {}, {}, {}, {}
epair = {}
for p = 0, 11 do pw[p] = 0; pc[p] = 0; pe[p] = {}; ppair[p] = {}; epair[p] = {} end
local mapstat = assert(io.open(root .. "/mapstat.txt", "w"))
tapg = prog:install_write_tap(0x900000, 0x92ffff, "stg_gfx", function(o, d, m)
  if frame >= tapfrom then
    local off = o - 0x900000
    local pg = off >> 14
    local w = (off >> 1) & 0x1fff
    local old = prog:read_u16(o & ~1)
    local nv = (old & ~m) | (d & m)
    pw[pg] = pw[pg] + 1
    if nv ~= old then
      pc[pg] = pc[pg] + 1
      pe[pg][w >> 1] = true
    end
  end
  return d
end)
-- at the end of each frame, every map entry that changed in it is read back (code word, attribute word) and the pair recorded: key = code * 512 + (attr & 0x1ff)
local function codes_dump()
  local f = assert(io.open(root .. "/codes.txt", "w"))
  f:write(string.format("S %d\n", scene_end or -1))
  for p = 0, 11 do
    local t = {}
    for c in pairs(ppair[p]) do t[#t + 1] = c end
    table.sort(t)
    f:write(string.format("K %d %s\n", p, table.concat(t, " ")))
  end
  f:close()
end
local function mapstat_frame()
  -- scene end: a page rewritten in full (4096 entries changed in one frame) after the first 200 frames of the fight = the game moved on (win screen, next match)
  if not scene_end and fs_env > 0 and frame > fs_env + 200 then
    for p = 0, 11 do
      local n = 0
      for _ in pairs(pe[p]) do n = n + 1 end
      if n >= 3500 then scene_end = frame; codes_dump(); break end
    end
  end
  local record = fs_env > 0 and frame >= fs_env + 30 and not scene_end
  for p = 0, 11 do
    if pw[p] > 0 then
      local n = 0
      local base = 0x900000 + p * 0x4000
      for ent in pairs(pe[p]) do
        n = n + 1
        if record then
          local k = prog:read_u16(base + ent * 4) * 512 + (prog:read_u16(base + ent * 4 + 2) & 0x1ff)
          ppair[p][k] = true; epair[p][k] = true
        end
      end
      mapstat:write(string.format("%d %d %d %d %d\n", frame, p, pw[p], pc[p], n))
      pw[p] = 0; pc[p] = 0; pe[p] = {}
    end
  end
end
-- stages2 DIAGNOSTIC: STG_RASTER=<n> forces the CPS-B raster line register (0x804150) to n, to measure where MAME splits the picture
if os.getenv("STG_RASTER") then
  rtap = prog:install_write_tap(0x804150, 0x804151, "stg_raster", function(o, d, m) return tonumber(os.getenv("STG_RASTER")) end)
end
local series = assert(io.open(root .. "/series.txt", "w"))
local function regs_words(name, n)
  local r = machine.memory.shares[name]; local u = {}
  for i = 0, n - 1 do u[#u+1] = string.format("%04x", r:read_u16(i * 2)) end
  return table.concat(u, " "), r.size
end
local function cap(tag)
  local a = machine.memory.shares[":gfxram"]
  local t = {}
  for o = 0, a.size - 2, 2 do local w = a:read_u16(o); t[#t+1] = string.char((w >> 8) & 0xff, w & 0xff) end
  local f = assert(io.open(string.format("%s/cap_%05d_vram.bin", root, frame), "wb")); f:write(table.concat(t)); f:close()
  local ra = regs_words(":cps_a_regs", 32); local rb = regs_words(":cps_b_regs", 32)
  local g = assert(io.open(string.format("%s/cap_%05d_regs.txt", root, frame), "w")); g:write("cps_a " .. ra .. "\ncps_b " .. rb .. "\n"); g:close()
  local p = machine.palettes[":palette"]
  t = {}
  for i = 0, p.entries - 1 do local c = p:pen_color(i); t[#t+1] = string.char((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff) end
  local h = assert(io.open(string.format("%s/cap_%05d_pal.bin", root, frame), "wb")); h:write(table.concat(t)); h:close()
  screen:snapshot(string.format("cap_%05d.png", frame))
end
-- effect maps (super move backgrounds). The map base registers seen between 60 frames before and 60 frames after the fight start (STG_FS) are
-- the stage's own. An "episode" starts when a layer's base points at another page and ends when all three are back. episodes.txt gets, per
-- episode: "E first last pages" and per page "C page codes" / "G page groups" (the tile codes and palette groups written to that page since the
-- last episode, so they describe that one move). Up to six layer-only stills with full state (dyn caps) are taken per run, 8 frames into an episode.
local normal = { {}, {}, {} }
local ep = nil
local nEp, nDyn = 0, 0
local dynhid = false
local epfile = assert(io.open(root .. "/episodes.txt", "w"))
local function ep_close(last)
  epfile:write(string.format("E %d %d %s\n", ep.first, last, table.concat((function() local t = {} for p in pairs(ep.pages) do t[#t + 1] = p end table.sort(t) return t end)(), ",")))
  local plist = {}
  for p in pairs(ep.pages) do plist[#plist + 1] = p end
  table.sort(plist)
  for _, p in ipairs(plist) do
    local t = {}
    for c in pairs(epair[p]) do t[#t + 1] = c end
    table.sort(t)
    epfile:write(string.format("K %d %s\n", p, table.concat(t, " ")))
    epair[p] = {}
  end
  epfile:flush()
  ep = nil
end
local function effect_check()
  if fs_env == 0 then return end
  local r = machine.memory.shares[":cps_a_regs"]
  if frame >= fs_env + 45 and frame < fs_env + 105 then
    for L = 1, 3 do normal[L][r:read_u16(2 * L)] = true end
    return
  end
  if frame < fs_env + 105 or scene_end then if ep then ep_close(ep.last) end return end
  local pages = {}
  local any = false
  for L = 1, 3 do
    local b = r:read_u16(2 * L)
    -- a base at or above 0x9200 is an effect page: in 12 stages x 8 runs no stage uses one for its own maps (stage maps are at 0x9080..0x91c0)
    if b >= 0x9200 then pages[((b << 8) & 0x3c000) >> 14] = true; any = true end
  end
  if any then
    if not ep then ep = { first = frame, pages = {} }; nEp = nEp + 1 end
    for p in pairs(pages) do ep.pages[p] = true end
    ep.last = frame
    if (frame - ep.first) % 3 == 0 then
      -- sample what the effect layer(s) show: the map entries inside the visible window of each layer whose base is not a stage page (entries the game wrote
      -- for an earlier move and left unchanged are not seen by the change tap, and the rest of the page holds stale tiles that are never drawn)
      local gr = machine.memory.shares[":gfxram"]
      local ra = machine.memory.shares[":cps_a_regs"]
      for L = 1, 3 do
        local b = ra:read_u16(2 * L)
        if b >= 0x9200 then
          local p = ((b << 8) & 0x3c000) >> 14
          local sz = (L == 1) and 8 or ((L == 2) and 16 or 32)
          local sx, sy = ra:read_u16(2 * (6 + 2 * (L - 1))), ra:read_u16(2 * (7 + 2 * (L - 1)))
          local c0, c1 = (sx + 64) // sz, (sx + 64 + 383) // sz
          local r0, r1 = (sy + 16) // sz, (sy + 16 + 223) // sz
          for r = r0, r1 do
            for c = c0, c1 do
              local rr, cc = r & 63, c & 63
              local idx
              if L == 1 then idx = (rr & 0x1f) + (cc << 5) + ((rr & 0x20) << 6)
              elseif L == 2 then idx = (rr & 0x0f) + (cc << 4) + ((rr & 0x30) << 6)
              else idx = (rr & 0x07) + (cc << 3) + ((rr & 0x38) << 6) end
              local a = p * 0x4000 + idx * 4
              epair[p][gr:read_u16(a) * 512 + (gr:read_u16(a + 2) & 0x1ff)] = true
            end
          end
        end
      end
    end
    -- sprites hidden only if no timed cap holds them hidden already; the dyn cap is taken only while they are hidden (an overlap of the two would show sprites)
    if frame == ep.first + 4 and nDyn < 6 and not hide then hide = true; dynhid = true; hide_entry0() end
    if frame == ep.first + 8 and nDyn < 6 and hide then cap(); nDyn = nDyn + 1 end
    if frame == ep.first + 9 and dynhid then hide = false; dynhid = false end
  elseif ep then
    if dynhid then hide = false; dynhid = false end
    ep_close(ep.last)
  end
end
local function effect_flush() if ep then ep_close(ep.last) end epfile:close() end
local log = assert(io.open(root .. "/log.txt", "w"))
local function dump()
  local share = bank == 0 and machine.memory.shares[":objram1"] or machine.memory.shares[":objram2"]
  local f = assert(io.open(string.format("%s/obj_%05d.bin", root, frame), "wb"))
  f:write(share:read_u8(0) and "" or "")
  local t = {}
  for o = 0, share.size - 2, 2 do local w = share:read_u16(o); t[#t+1] = string.char((w >> 8) & 0xff, w & 0xff) end
  f:write(table.concat(t)); f:close()
  local p = machine.palettes[":palette"]
  t = {}
  for i = 0, p.entries - 1 do local c = p:pen_color(i); t[#t+1] = string.char((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff) end
  local ps = table.concat(t)
  if ps ~= lastpal then
    local g = assert(io.open(string.format("%s/pal_%05d.bin", root, frame), "wb")); g:write(ps); g:close(); lastpal = ps
  end
end
local function dumpgfxram()
  local a = machine.memory.shares[":gfxram"]
  local t = {}
  for o = 0, a.size - 2, 2 do local w = a:read_u16(o); t[#t+1] = string.char((w >> 8) & 0xff, w & 0xff) end
  local f = assert(io.open(string.format("%s/vram_%05d.bin", root, frame), "wb")); f:write(table.concat(t)); f:close()
  local r = machine.memory.shares[":cps_a_regs"]
  local u = {}
  for o = 0, r.size - 2, 2 do u[#u+1] = string.format("%04x", r:read_u16(o)) end
  local g = assert(io.open(string.format("%s/regs_%05d.txt", root, frame), "w")); g:write(table.concat(u, "\n")); g:close()
end
sub = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  for _, e in ipairs(ev) do
    if e[1] == frame then
      local r = e[2]
      local ms, me, sd = r:match("^mash%s+(%d+)%s+(%d+)%s+(%d+)$")
      local a, w, v
      if ms then mash_from, mash_to, rng = tonumber(ms), tonumber(me), tonumber(sd)
      else a, w, v = r:match("^poke%s+(%x+)%s+(%d)%s+(%x+)$") end
      if ms then
      elseif a then
        if w == "1" then prog:write_u8(tonumber(a, 16), tonumber(v, 16)) else prog:write_u16(tonumber(a, 16), tonumber(v, 16)) end
        log:write(string.format("%d poke %s %s\n", frame, a, v))
      elseif r == "gfxram" then dumpgfxram()
      elseif r == "hide 1" then hide = true; hide_entry0()
      elseif r == "hide 0" then hide = false
      elseif r == "cap" then cap()
      elseif r == "wram" then
        local t = {}
        for o = 0xff0000, 0xfffffe, 2 do local w = prog:read_u16(o); t[#t+1] = string.char((w >> 8) & 0xff, w & 0xff) end
        local f = assert(io.open(string.format("%s/wram_%05d.bin", root, frame), "wb")); f:write(table.concat(t)); f:close()
      elseif r:match("^peek") then
        local pa, pl = r:match("^peek%s+(%x+)%s+(%d+)$")
        local s = {}
        for i = 0, tonumber(pl) - 1 do s[#s+1] = string.format("%02x", prog:read_u8(tonumber(pa, 16) + i)) end
        log:write(string.format("%d peek %s %s\n", frame, pa, table.concat(s, " ")))
      else
        local name, val = r:match("^(.-)%s+(%d)$")
        local fl = field(name)
        if fl then fl:set_value(tonumber(val)) else log:write("nofield " .. tostring(name) .. "\n") end
      end
    end
  end
  if frame >= mash_from and frame <= mash_to then
    if #queue == 0 then queue = plan() end
    local q = queue[1]
    setpad(q[1], q[2]); q[3] = q[3] - 1
    if q[3] <= 0 then table.remove(queue, 1) end
  elseif frame == mash_to + 1 and mash_to > 0 then setpad({}, {}) end
  if snapstep > 0 and frame % snapstep == 0 then screen:snapshot(string.format("f_%05d.png", frame)) end
  if frame >= d_from and frame <= d_to and (frame - d_from) % d_step == 0 then dump() end
  if frame >= mash_from and frame <= mash_to and frame % 4 == 0 then
    local ra = regs_words(":cps_a_regs", 24); local rb = regs_words(":cps_b_regs", 32)
    series:write(frame .. " A " .. ra .. " B " .. rb .. "\n")
  end
  mapstat_frame()
  effect_check()
  if frame >= last or (scene_end and frame >= scene_end + 40) then effect_flush(); regw:close(); mapstat:close(); if not scene_end then codes_dump() end series:close(); log:close(); if qs then qs:close() end; if sc then sc:close() end; machine:exit() end
end)
