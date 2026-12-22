-- audio2 lane: runs tools/fit/probe.lua (pad route, FIT_* env as there, FIT_SC/FIT_QS logs) and additionally dumps at the
-- frames in ZD_FRAMES (comma list): Z80 RAM 0xc000-0xffff (zram_<f>.bin) and 68000 work RAM 0xff0000-0xffffff (wr_<f>.bin).
-- env: FIT_TOOLS (folder of probe.lua), ZD_FRAMES. MAME tier, read-only taps.
dofile(os.getenv("FIT_TOOLS") .. "/probe.lua")
local machine = manager.machine
local zs = machine.devices[":audiocpu"].spaces["program"]
local prog = machine.devices[":maincpu"].spaces["program"]
local want = {}
for f in (os.getenv("ZD_FRAMES") or ""):gmatch("%d+") do want[tonumber(f)] = true end
local fr = 0
zd_sub = emu.add_machine_frame_notifier(function()
  fr = fr + 1
  if want[fr] then
    local t = {}
    for a = 0xc000, 0xffff do t[#t+1] = string.char(zs:read_u8(a)) end
    local f = assert(io.open(string.format("%s/zram_%05d.bin", os.getenv("FIT_ROOT"), fr), "wb")); f:write(table.concat(t)); f:close()
    t = {}
    for a = 0xff0000, 0xfffffe, 2 do local w = prog:read_u16(a); t[#t+1] = string.char((w >> 8) & 0xff, w & 0xff) end
    f = assert(io.open(string.format("%s/wr_%05d.bin", os.getenv("FIT_ROOT"), fr), "wb")); f:write(table.concat(t)); f:close()
  end
end)
