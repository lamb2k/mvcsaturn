-- MvC hostcheck2: level 4 and level 6 interrupts (raster, vectors 0x70 and 0x78, handlers 0x564 and 0x572) in a route, for the host runner. The golden records
-- only level 2 (vblank). At each entry: "R level k pc d0..d7 a0..a6 hash" where k = vblank interrupts taken so far (the host's curv), pc = interrupted pc (from the
-- stacked frame), the registers as at the entry, hash = FNV-style hash of work RAM (mask.txt ranges skipped) and object RAM 0x708000..0x709fff, the same state
-- the golden compares. Env: RT_OUT, RT_MASK (mask file), CPS2SAT_ROUTE + CPS2SAT_ROUTE_BITS (route input as golden.lua).
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local out = assert(io.open(assert(os.getenv("RT_OUT")), "w"))
local masked = {}
for l in io.lines(assert(os.getenv("RT_MASK"))) do
  local a, b = l:match("^(%x+)%s+(%x+)")
  if a then for x = tonumber(a, 16), tonumber(b, 16) do masked[x - 0xff0000] = true end end
end
local function hash()
  local h = 0xcbf29ce484222325
  for o = 0, 0xffff do
    if not masked[o] then h = (h ~ prog:read_u8(0xff0000 + o)) * 0x100000001b3 end
  end
  for o = 0, 0x1fff do h = (h ~ prog:read_u8(0x708000 + o)) * 0x100000001b3 end
  return h
end
local k = 0
taps = {}
local function rec(level, vec)
  return function(off, d, mask)
    if cpu.state["PC"].value ~= vec then return end
    local sp = cpu.state["SP"].value
    local t = {string.format("R %d %d %x", level, k, prog:read_u32(sp + 2) & 0xffffff)}
    for i = 0, 7 do t[#t + 1] = string.format("%x", cpu.state["D" .. i].value) end
    for i = 0, 6 do t[#t + 1] = string.format("%x", cpu.state["A" .. i].value) end
    t[#t + 1] = string.format("%x", hash())
    out:write(table.concat(t, " "), "\n")
  end
end
taps[1] = ops:install_read_tap(0x54a, 0x54b, "v", function(off, d, mask)
  if cpu.state["PC"].value ~= 0x68 then return end
  k = k + 1
end)
taps[2] = ops:install_read_tap(0x564, 0x565, "r4", rec(4, 0x70))
taps[3] = ops:install_read_tap(0x572, 0x573, "r6", rec(6, 0x78))
local steps, rlast, fields = {}, nil, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(assert(os.getenv("CPS2SAT_ROUTE"))) do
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
  if rlast and frame >= rlast then out:close(); m:exit() end
end)
