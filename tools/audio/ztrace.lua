-- audio2 lane: ZTRACE variant: also logs Z80 reads of RAM 0xf000-0xf0ff ("R frame pc addr val"). Used to see which Z80 variables a command reads.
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
local zcpu = machine.devices[":audiocpu"]
rtap = zs:install_read_tap(0xf000, 0xf0ff, "sw_rd", function(o, d, m)
  local pc = zcpu.state["CURPC"].value
  out:write(string.format("R %d %x %x %x\n", frame, pc, o, d & 0xff))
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
local i, ci, cmd, next_send = 1, 1, 0, 0
emu.register_frame_done(function()
  frame = frame + 1
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame == park_at then
    park = prog:install_write_tap(0x61801e, 0x61801f, "sw_park", function(o, d, m) if not injecting then return 0xffff end end)
    next_send = frame + 120
    if os.getenv("SW_STOPMUSIC") then  -- QUIET: stop the music, wait for the Z80 to go quiet
      send(0xff, 5); next_send = frame + tonumber(os.getenv("SW_QUIET") or "300")
    end
  end
  if park_at and frame >= next_send and next_send > 0 then
    if ci > #classes then out:close(); machine:exit(); return end
    out:write(string.format("S %d %d %d\n", frame, classes[ci], cmd))
    send(classes[ci], cmd)
    next_send = frame + gap
    cmd = cmd + 1
    if cmd > maxcmd then cmd = 0; ci = ci + 1 end
  end
end)
