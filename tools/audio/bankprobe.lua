-- audio2 lane: BANKPROBE (sweep2.lua head): for each message M in BP_CLASSES x 0..255 (class 0 only ids >= 0x3a) send M, then four probe
-- commands (class 1 id 0, class 5 id 0, class 4 id 93, class 8 id 64) whose sample bank follows the per-side voice-bank variable;
-- logs "S frame class id" and the Z80 writes. Finds which messages change the variable. env as sweep2.lua plus BP_CLASSES. MAME tier.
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
for c in os.getenv("SW_CLASSES"):gmatch("%d+") do classes[#classes+1] = tonumber(c) end
local maxcmd = tonumber(os.getenv("SW_MAXCMD") or "255"); local gap = tonumber(os.getenv("SW_GAP") or "40")
local out = assert(io.open(root .. "/sw.txt", "w"))
local frame, qlatch = 0, 0
qtap = zs:install_write_tap(0xd000, 0xd002, "sw_qs", function(o, d, m)
  if o == 0xd000 then qlatch = (qlatch & 0x00ff) | ((d & 0xff) << 8)
  elseif o == 0xd001 then qlatch = (qlatch & 0xff00) | (d & 0xff)
  else out:write(string.format("%d %x %x\n", frame, d & 0xff, qlatch)) end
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

local probes = { {1, 0}, {5, 0}, {4, 93}, {8, 64} }
local list = {}
for c in (os.getenv("BP_CLASSES") or "1,2,3,4,5,6,7,8"):gmatch("%d+") do
  c = tonumber(c)
  for id = (c == 0 and 0x3a or 0), 255 do list[#list+1] = {c, id} end
end
local gap = tonumber(os.getenv("SW_GAP") or "5")
local i = 1
local li, pi, next_send, baseline = 1, 0, 0, true
emu.register_frame_done(function()
  frame = frame + 1
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame == park_at then
    park = prog:install_write_tap(0x61801e, 0x61801f, "sw_park", function(o, d, m) if not injecting then return 0xffff end end)
    send(0xff, 5); next_send = frame + tonumber(os.getenv("SW_QUIET") or "300")
    -- baseline probes first
    pi = 1
  end
  if park_at and next_send > 0 and frame >= next_send then
    if li > #list then out:close(); machine:exit(); return end
    if pi == 0 and not baseline then
      out:write(string.format("M %d %d %d\n", frame, list[li][1], list[li][2])); send(list[li][1], list[li][2]); pi = 1
    else
      if pi == 0 then pi = 1 end
      local p = probes[pi]
      out:write(string.format("P %d %d %d\n", frame, p[1], p[2])); send(p[1], p[2])
      pi = pi + 1
      if pi > #probes then pi = 0; if baseline then baseline = false else li = li + 1 end end
    end
    next_send = frame + gap
  end
end)
