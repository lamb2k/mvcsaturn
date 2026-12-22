-- fit lane: dump the gfx and qsound regions once (derived data, stays under the work folder, never in git)
local out = os.getenv("FIT_ROOT")
local function dump(name, file)
  local r = manager.machine.memory.regions[name]
  local f = assert(io.open(out .. "/" .. file, "wb"))
  local t = {}
  local n = 0
  for o = 0, r.size - 4, 4 do
    local w = r:read_u32(o)
    t[#t+1] = string.char(w & 0xff, (w >> 8) & 0xff, (w >> 16) & 0xff, (w >> 24) & 0xff)
    if #t >= 16384 then f:write(table.concat(t)); t = {} end
  end
  f:write(table.concat(t)); f:close()
end
dump(":gfx", "gfx.bin"); dump(":qsound", "qsound.bin")
manager.machine:exit()
