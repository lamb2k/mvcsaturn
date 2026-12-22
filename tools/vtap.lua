-- MvC hostcheck: per-IRQ delta log of the video, palette, scroll/register and QSound-command memory the 68000 writes (CPS2 map), for the host runner's
-- VDP-side compare. Shadow = last byte the CPU wrote (MAME write taps), so it is independent of read-back behaviour.
-- File: "I k" at each level 2 IRQ entry (0x54a fetch, 0-based like the golden), followed by "B addr byte" for every byte whose last-written value
-- changed since the previous IRQ entry (state at entry of k = state at entry of k-1 plus these lines). Env: VT_OUT, VT_LAST (stop after IRQ index VT_LAST), PROBE_SEQ.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local out = assert(io.open(assert(os.getenv("VT_OUT")), "w"))
local last = tonumber(os.getenv("VT_LAST") or "7288")
local k = -1
local shadow, pending = {}, {}
local buf, nb = {}, 0
local function put(s) nb = nb + 1; buf[nb] = s; if nb >= 8192 then out:write(table.concat(buf, "\n"), "\n"); buf = {}; nb = 0 end end
local function flush() if nb > 0 then out:write(table.concat(buf, "\n"), "\n"); buf = {}; nb = 0 end end
taps = {}
taps[1] = ops:install_read_tap(0x54a, 0x54b, "irq", function(off, d, mask)
  if off ~= 0x54a then return end
  k = k + 1
  if k > last then flush(); out:close(); m:exit(); return end
  put(string.format("I %d", k))
  for a, v in pairs(pending) do
    if shadow[a] ~= v and not (shadow[a] == nil and v == 0) then put(string.format("B %x %x", a, v)); shadow[a] = v end
  end
  pending = {}
end)
local function wtap(lo, hi, name)
  taps[#taps + 1] = prog:install_write_tap(lo, hi, name, function(off, d, mask)
    local a = off & ~1
    if mask & 0xff00 ~= 0 then pending[a] = (d >> 8) & 0xff end
    if mask & 0x00ff ~= 0 then pending[a + 1] = d & 0xff end
  end)
end
wtap(0x400000, 0x40ffff, "cpsa")
wtap(0x618000, 0x619fff, "qs")
wtap(0x800000, 0x80ffff, "regs")
wtap(0x900000, 0x92ffff, "gfx")
local edges = {}
if os.getenv("PROBE_SEQ") and os.getenv("PROBE_SEQ") ~= "" then
  for l in io.lines(os.getenv("PROBE_SEQ")) do
    local f, name, v = l:match("^(%d+)%s+(.-)%s+(%d)%s*$")
    if f then edges[#edges + 1] = {tonumber(f), name, tonumber(v)} end
  end
end
local function field(name) for _, p in pairs(m.ioport.ports) do if p.fields[name] then return p.fields[name] end end end
-- Route mode (hostcheck2): CPS2SAT_ROUTE ("frame word" lines, "last N") + CPS2SAT_ROUTE_BITS ("tag|field;..."), the same as kit/tools/mame/golden.lua,
-- so the delta log comes from the same pad input as a route golden. The run ends at the route's last frame.
local route = os.getenv("CPS2SAT_ROUTE")
local steps, rlast, fields = {}, nil, {}
if route and route ~= "" then
  for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
    local tag, name = spec:match("^(.-)|(.*)$")
    fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
  end
  for l in io.lines(route) do
    local a, b = l:match("^(%d+) (%d+)")
    if a then steps[tonumber(a)] = tonumber(b) else rlast = tonumber(l:match("^last (%d+)") or "") or rlast end
  end
end
local frame = 0
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  for _, e in ipairs(edges) do if e[1] == frame then local f = field(e[2]); if f then f:set_value(e[3]) end end end
  local w = steps[frame]
  if w then
    for i, f in ipairs(fields) do
      if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end
    end
  end
  if (rlast and frame >= rlast) or (not rlast and frame >= 20000) then flush(); out:close(); m:exit() end
end)
