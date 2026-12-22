-- MvC identity probe (MAME 0.289, mvscur1). Drives real ports from a sequence file and logs work RAM bytes.
-- Env: PROBE_SEQ   file of "frame field value" lines (field = port field name, value 0/1; '#' comments)
--      PROBE_OUT   output folder (stills, state log); PROBE_LAST last frame; PROBE_SNAP snapshot every N frames
--      PROBE_WATCH "name=addr/size;..." work RAM bytes logged each PROBE_LOGSTEP frames to PROBE_OUT/state.txt
--      PROBE_POKE   DIAGNOSTIC memory pokes, "frame:addrhex:size:valuehex;..."
--      PROBE_DUMPAT frames at which work RAM is written to wram_<frame>.bin (outside git)
local m = manager.machine
local screen = m.screens[":screen"]
local prog = m.devices[":maincpu"].spaces["program"]
local ports = m.ioport.ports
local out = assert(os.getenv("PROBE_OUT"))
local last = tonumber(os.getenv("PROBE_LAST") or "600")
local snap = tonumber(os.getenv("PROBE_SNAP") or "0")
local logstep = tonumber(os.getenv("PROBE_LOGSTEP") or "10")
local edges = {}
local seq = os.getenv("PROBE_SEQ")
if seq and seq ~= "" then
  for l in io.lines(seq) do
    local f, name, v = l:match("^(%d+)%s+(.-)%s+(%d)%s*$")
    if f then edges[#edges + 1] = {tonumber(f), name, tonumber(v)} end
  end
end
local function field(name)
  for _, p in pairs(ports) do if p.fields[name] then return p.fields[name] end end
end
local watch = {}
for spec in (os.getenv("PROBE_WATCH") or ""):gmatch("[^;]+") do
  local n, a, s = spec:match("^(.-)=(%x+)/(%d)$")
  watch[#watch + 1] = {n, tonumber(a, 16), tonumber(s)}
end
local frame = 0
-- DIAGNOSTIC only: PROBE_POKE "frame:addr:size:value;..." writes work RAM once at that frame (a memory poke, not pad input)
local pokes = {}
for spec in (os.getenv("PROBE_POKE") or ""):gmatch("[^;]+") do
  local f, a, sz, v = spec:match("^(%d+):(%x+):(%d):(%x+)$")
  pokes[#pokes + 1] = {tonumber(f), tonumber(a, 16), tonumber(sz), tonumber(v, 16)}
end
local dumps = {}
for n in (os.getenv("PROBE_DUMPAT") or ""):gmatch("%d+") do dumps[tonumber(n)] = true end
local function dumpram()
  local f = assert(io.open(string.format("%s/wram_%05d.bin", out, frame), "wb"))
  local t = {}
  for a = 0xff0000, 0xffffff, 4 do t[#t + 1] = string.pack(">I4", prog:read_u32(a)) end
  f:write(table.concat(t)); f:close()
end
local log = assert(io.open(out .. "/state.txt", "w"))

local function rd(a, s)
  if s == 1 then return prog:read_u8(a) elseif s == 2 then return prog:read_u16(a) else return prog:read_u32(a) end
end
cps_probe = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  for _, e in ipairs(edges) do
    if e[1] == frame then
      local f = field(e[2])
      if f then f:set_value(e[3]) else print("nofield " .. e[2]) end
    end
  end
  for _, k in ipairs(pokes) do
    if k[1] == frame then
      if k[3] == 1 then prog:write_u8(k[2], k[4]) elseif k[3] == 2 then prog:write_u16(k[2], k[4]) else prog:write_u32(k[2], k[4]) end
    end
  end
  if dumps[frame] then dumpram() end
  if snap > 0 and frame % snap == 0 then screen:snapshot(string.format("f_%05d.png", frame)) end
  if #watch > 0 and frame % logstep == 0 then
    local t = {tostring(frame)}
    for _, w in ipairs(watch) do t[#t + 1] = string.format("%s=%0" .. (w[3] * 2) .. "x", w[1], rd(w[2], w[3])) end
    log:write(table.concat(t, " "), "\n")
  end
  if frame >= last then log:close(); m:exit() end
end)
