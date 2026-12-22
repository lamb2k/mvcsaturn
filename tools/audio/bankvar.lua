-- audio3 lane: does the same message give different voice banks over time with the 68000 parked? Replays a pad edge file to a match,
-- parks the 68000 (as sweep2.lua), sends ff 05, then every BV_GAP frames sends message BV_MSGS (e.g. "1:34,5:34") in turn, logging
-- "B frame ch sample-id table bank" for each voice-bank write (Z80 PC 0x1444) and "R frame msg hex" of Z80 RAM 0xf000..0xf1ff before each send.
-- env: BV_ROOT, BV_SEQ, BV_PARK frame, BV_GAP, BV_N sends, BV_MSGS. MAME tier; analysis only.
local machine = manager.machine
local root = os.getenv("BV_ROOT")
local prog = machine.devices[":maincpu"].spaces["program"]
local z = machine.devices[":audiocpu"]; local zs = z.spaces["program"]
local ports = { machine.ioport.ports[":IN0"].fields, machine.ioport.ports[":IN1"].fields, machine.ioport.ports[":IN2"].fields }
local function field(n) for _, p in ipairs(ports) do if p[n] then return p[n] end end end
local ev = {}
for line in io.lines(os.getenv("BV_SEQ")) do
  local f, name, v = line:match("^(%d+)%s+(.-)%s+(%d)%s*$")
  if f and field(name) then ev[#ev+1] = {tonumber(f), name, tonumber(v)} end
end
local park_at = tonumber(os.getenv("BV_PARK")); local gap = tonumber(os.getenv("BV_GAP") or "20"); local nmax = tonumber(os.getenv("BV_N") or "40")
local msgs = {}
for c, i in (os.getenv("BV_MSGS") or "1:34"):gmatch("(%d+):(%d+)") do msgs[#msgs+1] = {tonumber(c), tonumber(i)} end
local out = assert(io.open(root .. "/bv.txt", "w"))
local frame, qlatch = 0, 0
local function S(n) return z.state[n].value end
qtap = zs:install_write_tap(0xd000, 0xd002, "bv_qs", function(o, d, m)
  if o == 0xd000 then qlatch = (qlatch & 0x00ff) | ((d & 0xff) << 8)
  elseif o == 0xd001 then qlatch = (qlatch & 0xff00) | (d & 0xff)
  else
    local r = d & 0xff
    if r < 0x80 and (r & 7) == 0 then
      local ix = S("IX")
      out:write(string.format("B %d %x %x %x %x\n", frame, r >> 3, zs:read_u8(ix + 47) * 256 + zs:read_u8(ix + 46), zs:read_u8(ix + 49) * 256 + zs:read_u8(ix + 48), qlatch & 0x7fff, S("CURPC")))
    end
  end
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
local i, next_send, n, mi = 1, 0, 0, 1
emu.register_frame_done(function()
  frame = frame + 1
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame == park_at then
    park = prog:install_write_tap(0x61801e, 0x61801f, "bv_park", function(o, d, m) if not injecting then return 0xffff end end)
    send(0xff, 5); next_send = frame + 300
  end
  if park_at and next_send > 0 and frame >= next_send then
    if n >= nmax then out:close(); machine:exit(); return end
    local t = {}
    for a = 0xf000, 0xf1ff do t[#t+1] = string.format("%02x", zs:read_u8(a)) end
    out:write(string.format("R %d %s\n", frame, table.concat(t)))
    local m = msgs[mi]; mi = mi % #msgs + 1
    out:write(string.format("M %d %d %d\n", frame, m[1], m[2])); send(m[1], m[2])
    n = n + 1; next_send = frame + gap
  end
end)
