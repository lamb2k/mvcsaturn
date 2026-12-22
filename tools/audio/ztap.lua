-- audio lane: Z80 side taps. ZT_ROOT out dir, ZT_LAST frame, ZT_SEQ edge file (same format as tools/fit/probe.lua).
-- Logs Z80 reads of QSound shared RAM 0xC000-0xCFFF (pc, offset, data) and optionally dumps the Z80 program ROM+RAM
-- region to ZT_ROOT/z80mem.bin (analysis only, never committed).
local machine = manager.machine
local root = os.getenv("ZT_ROOT"); local last = tonumber(os.getenv("ZT_LAST"))
local z = machine.devices[":audiocpu"]; local zs = z.spaces["program"]
local ports = { machine.ioport.ports[":IN0"].fields, machine.ioport.ports[":IN1"].fields, machine.ioport.ports[":IN2"].fields }
local function field(n) for _, p in ipairs(ports) do if p[n] then return p[n] end end end
local ev = {}
for line in io.lines(os.getenv("ZT_SEQ")) do
  local f, name, v = line:match("^(%d+)%s+(.-)%s+(%d)%s*$")
  if f and field(name) then ev[#ev+1] = {tonumber(f), name, tonumber(v)} end
end
local frame = 0
local out = assert(io.open(root .. "/zr.txt", "w"))
local rt = zs:install_read_tap(0xc000, 0xcfff, "zt_r", function(o, d, m)
  out:write(string.format("%d %x %x %x\n", frame, z.state["CURPC"].value, o, d)) end)
local wt = zs:install_write_tap(0xc000, 0xcfff, "zt_w", function(o, d, m)
  out:write(string.format("%d W %x %x %x\n", frame, z.state["CURPC"].value, o, d)) end)
local i = 1
emu.register_frame_done(function()
  frame = frame + 1
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame == last then
    local f = assert(io.open(root .. "/z80mem.bin", "wb"))
    local t = {}
    for a = 0, 0xbfff do t[#t+1] = string.char(zs:read_u8(a)) end
    f:write(table.concat(t)); f:close()
    out:close(); machine:exit()
  end
end)
