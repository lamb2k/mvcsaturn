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
  if frame >= last then log:close(); if qs then qs:close() end; if sc then sc:close() end; machine:exit() end
end)
