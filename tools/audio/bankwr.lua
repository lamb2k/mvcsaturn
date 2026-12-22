-- audio3 lane (wrapper of tools/fit/probe.lua: env FIT_TOOLS FIT_ROOT FIT_SEQ FIT_LAST, mash bot included): log every Z80 write of a QSound chip register 0 (voice bank) and 5 (end, key-on) with the writer PC, Z80 registers,
-- and optionally the 68000 message mailbox at that moment. -- Output "frame pc ch reg data hl ix de bc" lines (all hex but frame). MAME tier; analysis only.
dofile(os.getenv("FIT_TOOLS") .. "/probe.lua")
local machine = manager.machine
local root = os.getenv("FIT_ROOT"); local last = tonumber(os.getenv("FIT_LAST"))
local z = machine.devices[":audiocpu"]; local zs = z.spaces["program"]
local frame, qlatch = 0, 0
local out = assert(io.open(root .. "/bw.txt", "w"))
local function S(n) return z.state[n].value end
wt = zs:install_write_tap(0xd000, 0xd002, "bw_qs", function(o, d, m)
  if o == 0xd000 then qlatch = (qlatch & 0x00ff) | ((d & 0xff) << 8)
  elseif o == 0xd001 then qlatch = (qlatch & 0xff00) | (d & 0xff)
  else
    local r = d & 0xff
    if r < 0x80 and ((r & 7) == 0 or (r & 7) == 5) then
      local ix = S("IX"); local cs = {}
      for k = 0, 79 do cs[#cs+1] = string.format("%02x", zs:read_u8(ix + k)) end
      out:write(string.format("%d %x %x %x %x %x %x %x %x %s\n", frame, S("CURPC"), r >> 3, r & 7, qlatch, S("HL"), ix, S("DE"), S("BC"), table.concat(cs)))
    end
  end
end)
emu.register_frame_done(function()
  frame = frame + 1
  if frame == last then out:close() end
end)
