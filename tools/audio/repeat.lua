-- audio2 lane: send one message (class SW_CLASS, id SW_ID) every SW_GAP frames from frame SW_FROM on, in a pad-driven match, with the 68000
-- NOT parked (the game keeps sending its own messages); logs "S frame class id" for ours and Z80 QSound writes as sweep.lua.
-- Used to see whether the sample bank behind one (class, id) changes while the match runs. MAME tier. env: SW_ROOT SW_SEQ SW_FROM SW_TO SW_CLASS SW_ID SW_GAP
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
local out = assert(io.open(root .. "/rp.txt", "w"))
local frame, qlatch = 0, 0
qtap = zs:install_write_tap(0xd000, 0xd002, "rp_qs", function(o, d, m)
  if o == 0xd000 then qlatch = (qlatch & 0x00ff) | ((d & 0xff) << 8)
  elseif o == 0xd001 then qlatch = (qlatch & 0xff00) | (d & 0xff)
  else out:write(string.format("%d %x %x\n", frame, d & 0xff, qlatch)) end
end)
msgtap = prog:install_write_tap(0x618000, 0x61801f, "rp_msg", function(o, d, m)
  if o == 0x618000 then out:write(string.format("G %d %x\n", frame, d & 0xff)) end
  if o == 0x618002 then out:write(string.format("g %d %x\n", frame, d & 0xff)) end
end)
local from, to, cls, id, gap = tonumber(os.getenv("SW_FROM")), tonumber(os.getenv("SW_TO")), tonumber(os.getenv("SW_CLASS")), tonumber(os.getenv("SW_ID")), tonumber(os.getenv("SW_GAP"))
local want = {}
for f in (os.getenv("RP_DUMP") or ""):gmatch("%d+") do want[tonumber(f)] = true end
local i = 1
emu.register_frame_done(function()
  frame = frame + 1
  if want[frame] then   -- Z80 RAM 0xc000-0xffff, to find the variable behind the voice bank
    local t = {}
    for a = 0xc000, 0xffff do t[#t+1] = string.char(zs:read_u8(a)) end
    local f = assert(io.open(string.format("%s/zr_%05d.bin", root, frame), "wb")); f:write(table.concat(t)); f:close()
  end
  while ev[i] and ev[i][1] <= frame do field(ev[i][2]):set_value(ev[i][3]); i = i + 1 end
  if frame >= from and (frame - from) % gap == 0 then
    local B = 0x618000
    prog:write_u8(B + 0x01, cls); prog:write_u8(B + 0x03, id); prog:write_u8(B + 0x0f, 0x10); prog:write_u8(B + 0x1f, 0)
    out:write(string.format("S %d %d %d\n", frame, cls, id))
  end
  if frame >= to then out:close(); machine:exit() end
end)
