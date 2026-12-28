-- audio2 lane: sweep.lua with the music stopped first (ff 05, then SW_QUIET frames of quiet) so background music key-ons do not
-- pollute the per-command segments. Differences from sweep.lua are marked QUIET.
-- audio lane: command sweep inside a match. Replays a pad edge file (tools/fit seqs: coin, start, picks) to the fight,
-- parks the 68000 (handshake byte forced, as inject.lua), then sends every (class, command) pair in SW_CLASSES x 0..SW_MAXCMD
-- one per SW_GAP frames and logs the Z80's QSound register writes ("frame addr data", as tools/fit qs.txt) plus a
-- "S frame class cmd" line per message. Analysis: tools/audio/cmdmap.py. MAME tier, no pad input beyond the edge file.
-- env: SW_ROOT out dir, SW_SEQ edge file, SW_PARK frame to park at, SW_CLASSES "0,1,2,...", SW_MAXCMD (default 255), SW_GAP (default 40)
local machine = manager.machine
local root = os.getenv("SW_ROOT")
local prog = machine.devices[":maincpu"].spaces["program"]
local zs = machine.devices[":audiocpu"].spaces["program"]
local ports = { machine.ioport.ports[":IN0"].fields, machine.ioport.ports[":IN1"].fields, machine.ioport.ports[":IN2"].fields }
local function field(n) for _, p in ipairs(ports) do if p[n] then return p[n] end end end
local ev = {}
for line in io.lines(os.getenv("SW_SEQ")) do
  local f, name, v = line:match("^(%d+)%s+(.-)%s+(%d)%s*$")
  if f and field(name) then ev[#ev+1] = {tonumber(f), name, tonumber(v)} end
end
local park_at = tonumber(os.getenv("SW_PARK"))
local classes = {}

local out = assert(io.open(root .. "/sw.txt", "w"))
local frame, qlatch = 0, 0
local vol = {}
qtap = zs:install_write_tap(0xd000, 0xd002, "sw_qs", function(o, d, m)
  if o == 0xd000 then qlatch = (qlatch & 0x00ff) | ((d & 0xff) << 8)
  elseif o == 0xd001 then qlatch = (qlatch & 0xff00) | (d & 0xff)
  else local a = d & 0xff; if a < 0x80 and (a & 7) == 6 then vol[a >> 3] = qlatch end; out:write(string.format("%d %x %x\n", frame, a, qlatch)) end
end)
local injecting = false
local function send(w0, cmd)
  injecting = true
  local B = 0x618000
  for _, o in ipairs({0x06, 0x08}) do prog:write_u8(B + o + 1, 0) end
  prog:write_u8(B + 0x01, w0); prog:write_u8(B + 0x03, cmd); prog:write_u8(B + 0x05, 0)
  for _, o in ipairs({0x0c, 0x10, 0x16, 0x18, 0x12, 0x14, 0x1e}) do prog:write_u8(B + o + 1, 0) end
  prog:write_u8(B + 0x0f, 0x10)
  injecting = false
end

-- speed lane: only the commands of SW_LIST, each alone: the next one when every voice has been at volume 0 for 20 frames, or after SW_CAP
local list = {}; for l in io.lines(os.getenv("SW_LIST")) do local a, b = l:match("(%d+) (%d+)"); if a then list[#list+1] = {tonumber(a), tonumber(b)} end end
local cap = tonumber(os.getenv("SW_CAP") or "900"); local i, n, sent, quiet = 1, 0, 0, 0
emu.register_frame_done(function()
  frame = frame + 1
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame == park_at then
    park = prog:install_write_tap(0x61801e, 0x61801f, "sw_park", function(o, d, m) if not injecting then return 0xffff end end)
    send(0xff, 5); sent = frame + 300
  end
  if frame < park_at or (n == 0 and frame < sent) then return end
  local loud = false; for _, v in pairs(vol) do if v ~= 0 then loud = true end end
  quiet = loud and 0 or quiet + 1
  if n == 0 or (frame - sent >= 25 and quiet >= 20) or frame - sent >= cap then
    if n > 0 then out:write(string.format("E %d %d\n", frame, loud and 1 or 0)) end
    if loud then send(0xff, 0) end
    n = n + 1; if n > #list then out:close(); machine:exit(); return end
    vol = {}; quiet = 0; sent = frame
    out:write(string.format("S %d %d %d\n", frame, list[n][1], list[n][2])); send(list[n][1], list[n][2])
  end
end)
