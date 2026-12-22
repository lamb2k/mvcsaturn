-- gfx lane capture (MAME 0.289, mvscur1). Plays a pad sequence and, at chosen frames, dumps what the picture is made of:
-- the full still, both object RAM banks, the palette, CPS-A/B registers and (optionally) the 192 KB scroll RAM. Also writes a sprite tile census
-- (every sprite tile code the lists name, per frame range) for the art pack builder. Pad input only; nothing is poked.
-- env: GC_ROOT out dir, GC_LAST last frame, GC_SEQ edge file ("<frame> <field name> <0|1>", like tools/fit/probe.lua) or GC_ROUTE (+ GC_BITS) a route file
--      ("<frame> <word>" lines, bit order = tools/routes/bits.txt), GC_CAPS "f1,f2,..." frames to capture, GC_VRAM=1 also dump scroll RAM at the caps,
--      GC_CENSUS=1 write census.txt (tile code, first frame, last frame, frames seen), GC_MODEFILE=1 write modes.txt (mode word changes)
local m = manager.machine
local screen = m.screens[":screen"]
local prog = m.devices[":maincpu"].spaces["program"]
local root = assert(os.getenv("GC_ROOT"))
local last = tonumber(assert(os.getenv("GC_LAST")))
local caps = {}
for f in (os.getenv("GC_CAPS") or ""):gmatch("%d+") do caps[tonumber(f)] = true end
local census_on = os.getenv("GC_CENSUS") == "1"
local ports = { m.ioport.ports[":IN0"].fields, m.ioport.ports[":IN1"].fields, m.ioport.ports[":IN2"].fields }
local function field(n) for _, p in ipairs(ports) do if p[n] then return p[n] end end end
local ev, steps = {}, {}
if os.getenv("GC_SEQ") then
  for line in io.lines(os.getenv("GC_SEQ")) do
    local f, rest = line:match("^(%d+)%s+(.+)$")
    if f then ev[#ev + 1] = { tonumber(f), rest } end
  end
end
local names, fields = {}, {}
if os.getenv("GC_ROUTE") then
  for n in assert(os.getenv("GC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
  for i, n in ipairs(names) do fields[i] = field(n); assert(fields[i], "no field " .. n) end
  for l in io.lines(os.getenv("GC_ROUTE")) do
    local a, b = l:match("^(%d+) (%d+)")
    if a then steps[tonumber(a)] = tonumber(b) end
  end
end
local log = assert(io.open(root .. "/log.txt", "w"))
local modes = os.getenv("GC_MODEFILE") == "1" and assert(io.open(root .. "/modes.txt", "w")) or nil
local lastmode = -1
local census = {}   -- code -> {first, last, n}
local function u16s(share)
  local t = {}
  for o = 0, share.size - 2, 2 do local w = share:read_u16(o); t[#t + 1] = string.char((w >> 8) & 0xff, w & 0xff) end
  return table.concat(t)
end
local function wr(name, data) local f = assert(io.open(root .. "/" .. name, "wb")); f:write(data); f:close() end
local function census_bank(frame, share)
  for i = 0, 0x3ff do
    local o = i * 8
    local yw, aw = share:read_u16(o + 2), share:read_u16(o + 6)
    if yw >= 0x8000 or aw >= 0xff00 then break end
    local cw = share:read_u16(o + 4)
    local code = cw + ((yw & 0x6000) << 3)
    local nx, ny = ((aw >> 8) & 15) + 1, ((aw >> 12) & 15) + 1
    local fx, fy = (aw >> 5) & 1, (aw >> 6) & 1
    for ty = 0, ny - 1 do
      for tx = 0, nx - 1 do
        local t
        if fx ~= 0 or fy ~= 0 then t = code + (fx ~= 0 and (nx - 1 - tx) or tx) + 0x10 * (fy ~= 0 and (ny - 1 - ty) or ty)
        else t = (code & ~0xf) + ((code + tx) & 0xf) + 0x10 * ty end
        local c = census[t]
        if not c then census[t] = { frame, frame, 1 } else c[2] = frame; if c.lf ~= frame then c[3] = c[3] + 1; c.lf = frame end end
      end
    end
  end
end
local every, from = tonumber(os.getenv("GC_EVERY") or "0"), tonumber(os.getenv("GC_FROM") or "0")   -- GC_EVERY=N: also capture every N frames from GC_FROM (screen packs, tools/gfx/screen_pack.py)
local stage_poke = tonumber(os.getenv("GC_STAGE") or "")   -- DIAGNOSTIC: stage id poked into 0xff4113 in mode 4 from game frame GC_STAGE_GF (default 1900)
local stage_poke_gf = tonumber(os.getenv("GC_STAGE_GF") or "1900")
local lite = os.getenv("GC_LITE") == "1"   -- GC_LITE=1: only the still and the register and mode text (still pairs by game state)
local function cap(frame)
  if not lite then
  local o1, o2 = m.memory.shares[":objram1"], m.memory.shares[":objram2"]
  wr(string.format("obj1_%05d.bin", frame), u16s(o1)); wr(string.format("obj2_%05d.bin", frame), u16s(o2))
  local p = m.palettes[":palette"]
  local t = {}
  for i = 0, p.entries - 1 do local c = p:pen_color(i); t[#t + 1] = string.char((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff) end
  wr(string.format("pal_%05d.bin", frame), table.concat(t))
  end
  local ra, rb = m.memory.shares[":cps_a_regs"], m.memory.shares[":cps_b_regs"]
  local ua, ub = {}, {}
  for o = 0, ra.size - 2, 2 do ua[#ua + 1] = string.format("%04x", ra:read_u16(o)) end
  for o = 0, rb.size - 2, 2 do ub[#ub + 1] = string.format("%04x", rb:read_u16(o)) end
  wr(string.format("regs_%05d.txt", frame), "cps_a " .. table.concat(ua, " ") .. "\ncps_b " .. table.concat(ub, " ") ..
     string.format("\nmode %04x stage %02x/%02x gamef %04x\n", prog:read_u16(0xff4104), prog:read_u8(0xff4113), prog:read_u8(0xff4160), prog:read_u16(0xff448a)))
  if os.getenv("GC_VRAM") == "1" then wr(string.format("vram_%05d.bin", frame), u16s(m.memory.shares[":gfxram"])) end
  screen:snapshot(string.format("full_%05d.png", frame))
  log:write(string.format("%d cap\n", frame)); log:flush()
end
local frame = 0
sub = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  for _, e in ipairs(ev) do
    if e[1] == frame then
      local name, val = e[2]:match("^(.-)%s+(%d)$")
      local fl = name and field(name)
      if fl then fl:set_value(tonumber(val)) else log:write("nofield " .. tostring(e[2]) .. "\n") end
    end
  end
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if stage_poke and prog:read_u16(0xff4104) == 4 and prog:read_u16(0xff448a) >= stage_poke_gf then   -- DIAGNOSTIC (GC_STAGE=n): both sides fight on the same stage
    prog:write_u8(0xff4113, stage_poke)   -- the stage id byte only: 0xff4160 is the stage card (round) number, poking it stops the game reaching the fight
  end
  if modes then
    local md = prog:read_u16(0xff4104)
    if md ~= lastmode then modes:write(string.format("%d mode %d -> %d stage %02x gamef %d\n", frame, lastmode, md, prog:read_u8(0xff4160), prog:read_u16(0xff448a))); lastmode = md; modes:flush() end
  end
  if census_on then census_bank(frame, m.memory.shares[":objram1"]); census_bank(frame, m.memory.shares[":objram2"]) end
  if caps[frame] or (every > 0 and frame >= from and (frame - from) % every == 0) then cap(frame) end
  if frame >= last then
    if census_on then
      local f = assert(io.open(root .. "/census.txt", "w"))
      local ks = {}
      for k in pairs(census) do ks[#ks + 1] = k end
      table.sort(ks)
      for _, k in ipairs(ks) do local c = census[k]; f:write(string.format("%x %d %d %d\n", k, c[1], c[2], c[3])) end
      f:close()
    end
    log:close(); if modes then modes:close() end
    m:exit()
  end
end)
