-- audio3 lane: dump Z80 address space 0x0000-0xffff (as the Z80 sees it, bank window as currently mapped) at frame ZD_AT of a seq run. env ZD_ROOT, ZD_SEQ, ZD_AT. Analysis only.
local machine = manager.machine
local root = os.getenv("ZD_ROOT"); local at = tonumber(os.getenv("ZD_AT"))
local zs = machine.devices[":audiocpu"].spaces["program"]
local ports = { machine.ioport.ports[":IN0"].fields, machine.ioport.ports[":IN1"].fields, machine.ioport.ports[":IN2"].fields }
local function field(n) for _, p in ipairs(ports) do if p[n] then return p[n] end end end
local ev = {}
for line in io.lines(os.getenv("ZD_SEQ")) do
  local f, name, v = line:match("^(%d+)%s+(.-)%s+(%d)%s*$")
  if f and field(name) then ev[#ev+1] = {tonumber(f), name, tonumber(v)} end
end
local frame, i = 0, 1
emu.register_frame_done(function()
  frame = frame + 1
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame == at then
    local f = assert(io.open(root .. "/z80_" .. at .. ".bin", "wb")); local t = {}
    for a = 0, 0xffff do t[#t+1] = string.char(zs:read_u8(a)) end
    f:write(table.concat(t)); f:close(); machine:exit()
  end
end)
