-- MvC hostcheck2: targets of the unresolved computed jump/call sites (MAME exec taps on the 8 site addresses only, so a 127k-frame route is cheap).
-- Writes "site target count" lines at the end. Env: DT_OUT, CPS2SAT_ROUTE + CPS2SAT_ROUTE_BITS (same route input as golden.lua), DT_SITES "addr:reg[:idx];..." (hex).
local m = manager.machine
local cpu = m.devices[":maincpu"]
local ops = cpu.spaces["opcodes"]
local out = assert(os.getenv("DT_OUT"))
local sites = {}
for a, r, ix in (os.getenv("DT_SITES") or ""):gmatch("(%x+):(%w+):?(%w*)") do sites[#sites + 1] = {tonumber(a, 16), r, ix} end
local seen = {}
taps = {}
local function val(n) return cpu.state[n].value end
for _, s in ipairs(sites) do
  taps[#taps + 1] = ops:install_read_tap(s[1], s[1] + 1, "dt" .. s[1], function(off, d, mask)
    if off ~= s[1] or val("PC") ~= s[1] then return end
    local t = val(s[2])
    if s[3] ~= "" then local x = val(s[3]) & 0xffff; if x >= 0x8000 then x = x - 0x10000 end; t = (t + x) & 0xffffffff end
    local k = string.format("%x %x", s[1], t)
    seen[k] = (seen[k] or 0) + 1
  end)
end
local route = os.getenv("CPS2SAT_ROUTE")
local steps, rlast, fields = {}, nil, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(route) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else rlast = tonumber(l:match("^last (%d+)") or "") or rlast end
end
local frame = 0
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then
    for i, f in ipairs(fields) do
      if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end
    end
  end
  if rlast and frame >= rlast then
    local h = assert(io.open(out, "w"))
    for k, n in pairs(seen) do h:write(k, " ", n, "\n") end
    h:close()
    m:exit()
  end
end)
