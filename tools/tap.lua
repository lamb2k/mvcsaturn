-- MvC identity: log who reads or writes an address range (program space), with the 68000 PC. Keeps one line per
-- distinct (kind, pc, address>>TAP_SHIFT) and a count. PC is the instruction after the access (skewed +2..+6).
-- Kinds: R = data read (program space), O = read through the opcode space (fetches and PC-relative reads), W = write.
-- Env: TAP_OUT file; TAP_READ "lo-hi;lo-hi" (hex); TAP_WRITE "lo-hi;..."; TAP_SHIFT (default 0); TAP_FROM frame to start;
--      TAP_LAST frame to stop; PROBE_SEQ file of "frame field value" edges (real port input)
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local out = assert(os.getenv("TAP_OUT"))
local shift = tonumber(os.getenv("TAP_SHIFT") or "0")
local from = tonumber(os.getenv("TAP_FROM") or "0")
local last = tonumber(os.getenv("TAP_LAST") or "1000")
local frame, seen, order = 0, {}, {}
local function note(kind, off, data)
  if frame < from then return end
  local pc = cpu.state["CURPC"].value
  local k = string.format("%s %06x %06x", kind, pc, off >> shift)
  local e = seen[k]
  if e then e.n = e.n + 1 else e = {n = 1, data = data, f = frame}; seen[k] = e; order[#order + 1] = k end
end
taps = {}
for kind, env in (function() local t = {{"R", "TAP_READ"}, {"W", "TAP_WRITE"}}; local i = 0
    return function() i = i + 1; if t[i] then return t[i][1], os.getenv(t[i][2]) end end end)() do
  for lo, hi in (env or ""):gmatch("(%x+)%-(%x+)") do
    local l, h = tonumber(lo, 16), tonumber(hi, 16)
    if kind == "R" then
      local ops = cpu.spaces["opcodes"]
      taps[#taps + 1] = ops:install_read_tap(l, h, "tapo" .. #taps, function(off, d, mask) note("O", off, d) end)
      taps[#taps + 1] = prog:install_read_tap(l, h, "tapr" .. #taps, function(off, d, mask) note("R", off, d) end)
    else
      taps[#taps + 1] = prog:install_write_tap(l, h, "tapw" .. #taps, function(off, d, mask) note("W", off, d) end)
    end
  end
end
local edges = {}
if os.getenv("PROBE_SEQ") and os.getenv("PROBE_SEQ") ~= "" then
  for l in io.lines(os.getenv("PROBE_SEQ")) do
    local f, name, v = l:match("^(%d+)%s+(.-)%s+(%d)%s*$")
    if f then edges[#edges + 1] = {tonumber(f), name, tonumber(v)} end
  end
end
local function field(name) for _, p in pairs(m.ioport.ports) do if p.fields[name] then return p.fields[name] end end end
tapf = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  for _, e in ipairs(edges) do if e[1] == frame then local f = field(e[2]); if f then f:set_value(e[3]) end end end
  if frame >= last then
    local f = assert(io.open(out, "w"))
    for _, k in ipairs(order) do local e = seen[k]; f:write(string.format("%s n=%d first_frame=%d data=%x\n", k, e.n, e.f, e.data)) end
    f:close(); m:exit()
  end
end)
