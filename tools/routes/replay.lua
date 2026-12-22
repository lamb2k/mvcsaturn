-- MvC route replay check (MAME 0.289, mvscur1): plays a route file ("frame word" lines + "last N", the format
-- tools/mkroute.py and kit/tools/mame/golden.lua use) through the real port fields exactly like golden.lua does, and logs
-- the same checkpoints as bot.lua (mode changes, work RAM checksum every CK frames), so a bot run and its replay can be
-- compared line by line. Env: RP_ROUTE, RP_OUT (folder), RP_BITS ("name;name;..."), RP_CK (default 1000), RP_SNAP.
local m = manager.machine
local screen = m.screens[":screen"]
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("RP_OUT"))
local ck = tonumber(os.getenv("RP_CK") or "1000")
local snapn = tonumber(os.getenv("RP_SNAP") or "0")
local names = {}
for n in assert(os.getenv("RP_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do
  for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end
  assert(fields[i], "no field " .. n)
end
local steps, last = {}, nil
for l in io.lines(assert(os.getenv("RP_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else last = tonumber(l:match("^last (%d+)") or "") or last end
end
last = tonumber(os.getenv("RP_LAST") or "") or last
local saveat = tonumber(os.getenv("RP_SAVEAT") or "")
local savename = os.getenv("RP_SAVENAME") or "snap1"
local log = assert(io.open(out .. "/state.txt", "w"))
local frame, lastmode = 0, -1
local path = os.getenv("RP_CADENCE_LUA")
local cadence = path and dofile(path)(prog, out)
local nl = string.char(10)
local function crc()
  local h = 0
  for a = 0xff0000, 0xffffff, 4 do h = (h * 31 + prog:read_u32(a)) & 0xffffffff end
  return h
end
cps_replay = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then
    for i, f in ipairs(fields) do
      if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end
    end
  end
  local mode = prog:read_u16(0xff4104)
  if cadence then cadence(frame, mode, last) end
  if mode ~= lastmode then log:write(string.format("%d MODE %d -> %d won=%d" .. nl, frame, lastmode, mode, prog:read_u8(0xff4081))); lastmode = mode end
  if frame % ck == 0 then log:write(string.format("%d CK %08x" .. nl, frame, crc())) end
  if snapn > 0 and frame % snapn == 0 then screen:snapshot(string.format("f_%05d.png", frame)) end
  if saveat and frame == saveat then m:save(savename) end
  if frame >= last then log:write(string.format("%d END %08x" .. nl, frame, crc())); log:close(); m:exit() end
end)
