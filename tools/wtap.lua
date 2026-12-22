-- MvC hostcheck: write-level trace of work RAM (and object RAM) with the golden IRQ index, for the host-vs-MAME write differential.
-- Output lines match the host runner's trace after tools/host/wcmp.py normalises them: "I k" at each level 2 IRQ entry (0x54a fetch,
-- 0-based like the golden), "W pc addr data mask" (16-bit bus write, mask 0xffff/0xff00/0x00ff) while WT_FROM <= k <= WT_TO.
-- Env: WT_OUT file, WT_FROM, WT_TO (IRQ indexes), WT_LAST frame cap, PROBE_SEQ pad edges. Stops (exits MAME) after IRQ WT_TO+1 starts.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local out = assert(io.open(assert(os.getenv("WT_OUT")), "w"))
local from = tonumber(os.getenv("WT_FROM") or "0")
local to = tonumber(os.getenv("WT_TO") or "0")
local last = tonumber(os.getenv("WT_LAST") or "100000")
local k = -1
local frame = 0
local buf, nb = {}, 0
local function flush() out:write(table.concat(buf, "\n"), "\n"); buf = {}; nb = 0 end
local function put(s) nb = nb + 1; buf[nb] = s; if nb >= 4096 then flush() end end
taps = {}
taps[1] = ops:install_read_tap(0x54a, 0x54b, "irq", function(off, d, mask)
  if off ~= 0x54a then return end
  k = k + 1
  if k > to + 1 then flush(); out:close(); m:exit(); return end
  if k >= from then put(string.format("I %d", k)) end
end)
local function wtap(lo, hi, name)
  taps[#taps + 1] = prog:install_write_tap(lo, hi, name, function(off, d, mask)
    if k >= from and k <= to then put(string.format("W %x %x %x %x", cpu.state["CURPC"].value, off, d & 0xffff, mask & 0xffff)) end
  end)
end
wtap(0xff0000, 0xffffff, "wram")
wtap(0x700000, 0x70ffff, "obj")
local edges = {}
if os.getenv("PROBE_SEQ") and os.getenv("PROBE_SEQ") ~= "" then
  for l in io.lines(os.getenv("PROBE_SEQ")) do
    local f, name, v = l:match("^(%d+)%s+(.-)%s+(%d)%s*$")
    if f then edges[#edges + 1] = {tonumber(f), name, tonumber(v)} end
  end
end
local function field(name) for _, p in pairs(m.ioport.ports) do if p.fields[name] then return p.fields[name] end end end
-- Route mode (hostcheck2): CPS2SAT_ROUTE ("frame word" lines) + CPS2SAT_ROUTE_BITS ("tag|field;..."), same input as kit/tools/mame/golden.lua.
local route = os.getenv("CPS2SAT_ROUTE")
local steps, fields = {}, {}
if route and route ~= "" then
  for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
    local tag, name = spec:match("^(.-)|(.*)$")
    fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
  end
  for l in io.lines(route) do
    local a, b = l:match("^(%d+) (%d+)")
    if a then steps[tonumber(a)] = tonumber(b) end
  end
end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  for _, e in ipairs(edges) do if e[1] == frame then local f = field(e[2]); if f then f:set_value(e[3]) end end end
  local w = steps[frame]
  if w then
    for i, f in ipairs(fields) do
      if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end
    end
  end
  if frame >= last then flush(); out:close(); m:exit() end
end)
