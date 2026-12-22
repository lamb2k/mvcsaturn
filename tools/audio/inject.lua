-- audio lane: inject sound messages into the QSound shared RAM exactly as the 68000 does, then keep the game from
-- sending anything else, and stop MAME after INJ_LAST frames. Used by render_music.py / render_cmds.py (one wav per
-- run with -wavwrite). Parking method: see PARK below.
-- env: INJ_MSGS  file, lines "<frame> <w0 hex> <cmd hex> [pan hex, default 10]" (frame counted from power-on),
--      INJ_LAST  last frame, INJ_HALT frame at which the 68000 is parked (default 560, 0 = never),
--      INJ_LOG   optional log file.
local machine = manager.machine
local cpu = machine.devices[":maincpu"]
local prog = cpu.spaces["program"]
local msgs = {}
for l in io.lines(os.getenv("INJ_MSGS")) do
  local f, a, b, p = l:match("^(%d+)%s+(%x+)%s+(%x+)%s*(%x*)")
  if f then msgs[#msgs+1] = {tonumber(f), tonumber(a,16), tonumber(b,16), tonumber(p ~= "" and p or "10", 16)} end
end
local last = tonumber(os.getenv("INJ_LAST")); local halt_at = tonumber(os.getenv("INJ_HALT") or "560")
local log = os.getenv("INJ_LOG") and assert(io.open(os.getenv("INJ_LOG"), "w"))
local injecting = false
local function send(w0, cmd, pan)
  injecting = true
  -- word offsets as the 68000 writes them (byte writes to the odd address): 0 class, 2 command, 4.. arguments, 0xe pan/level
  local B = 0x618000
  for _, o in ipairs({0x06, 0x08}) do prog:write_u8(B + o + 1, 0) end
  prog:write_u8(B + 0x01, w0); prog:write_u8(B + 0x03, cmd); prog:write_u8(B + 0x05, 0)
  for _, o in ipairs({0x0c, 0x10, 0x16, 0x18, 0x12, 0x14, 0x1e}) do prog:write_u8(B + o + 1, 0) end
  prog:write_u8(B + 0x0f, pan)
  injecting = false
end
local f, i = 0, 1
emu.register_frame_done(function()
  f = f + 1
  if halt_at > 0 and f == halt_at then
    -- PARK: the 68000's handshake byte (offset 0x1e) is forced to 0xff from here on, as the AvP lane does, so the Z80
    -- never accepts a game message; this script is the only sender.
    park = prog:install_write_tap(0x61801e, 0x61801f, "inj_park", function(o, d, m) if not injecting then return 0xffff end end)
  end
  while msgs[i] and msgs[i][1] <= f do
    send(msgs[i][2], msgs[i][3], msgs[i][4])
    if log then log:write(string.format("%d send %x %x time %.3f\n", f, msgs[i][2], msgs[i][3], machine.time:as_double())) end
    i = i + 1
  end
  if log and f % 200 == 0 then log:write(string.format("%d pc=%x sr=%x\n", f, cpu.state["CURPC"].value, cpu.state["SR"].value)) end
  if f >= last then if log then log:close() end machine:exit() end
end)
