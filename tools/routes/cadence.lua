-- Optional passive MAME recorder for tools/ymir/arcade_cadence.py.
-- Call the returned function from replay.lua with the frame and mode.
return function(prog, out)
  local events = assert(io.open(out .. "/io532.tsv", "w"))
  local combat = assert(io.open(out .. "/arcade.tsv", "w"))
  local frame = 0
  local function byte(a) return prog:read_u8(0xff0000 + a) end
  local function word(a) return prog:read_u16(0xff0000 + a) end
  local function long(a) return prog:read_u32(0xff0000 + a) end
  local function record(kind)
    return function(off, value, mask)
      if not events then return end
      events:write(table.concat({frame, word(0x448a), byte(0x4114) & 127,
                                 kind, off, value, mask}, " "), "\n")
    end
  end
  local taps = {}
  for _, addr in ipairs({0x804000, 0x804010, 0x804020}) do
    taps[#taps+1] = prog:install_read_tap(addr, addr+1, "mvc_pad"..addr, record(0))
  end
  taps[#taps+1] = prog:install_write_tap(0xff4114, 0xff4115, "mvc_tick", record(1))
  return function(current, mode, last)
    frame = current
    if mode == 8 then
      local t = {frame, word(0x448a), byte(0x4114) & 127, byte(0x4008), word(0x4494)}
      for j=0,3 do t[#t+1] = long(0x40c8+4*j) end
      for j=0,3 do
        local p = 0x3000 + 1024*j
        for _, v in ipairs({word(p+0x52), word(p+0x10), word(p+0x14), word(p+0x270),
                            byte(p+0x273), byte(p+0x274), long(p+0x60), long(p+0x40)}) do
          t[#t+1] = v
        end
      end
      for _, v in ipairs({byte(0x4113), long(0x40b0), long(0x40b4), long(0x40d8)}) do
        t[#t+1] = v
      end
      combat:write(table.concat(t, " "), "\n")
    end
    if frame >= last then
      for _, tap in ipairs(taps) do tap:remove() end
      events:close()
      events = nil
      combat:close()
    end
  end
end
