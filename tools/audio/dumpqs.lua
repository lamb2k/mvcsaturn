-- audio lane: dump the QSound sample region once to QS_ROOT/qsound.bin (derived data, work folder only, never in git).
local r = manager.machine.memory.regions[":qsound"]
local f = assert(io.open(os.getenv("QS_ROOT") .. "/qsound.bin", "wb"))
local t = {}
for o = 0, r.size - 4, 4 do
  local w = r:read_u32(o)
  t[#t+1] = string.char(w & 0xff, (w >> 8) & 0xff, (w >> 16) & 0xff, (w >> 24) & 0xff)
  if #t >= 16384 then f:write(table.concat(t)); t = {} end
end
f:write(table.concat(t)); f:close()
manager.machine:exit()
