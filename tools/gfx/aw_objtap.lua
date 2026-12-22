-- artwalk: classify the sprite tiles a route draws by game mode and palette. Every 3rd frame it reads the active object RAM list, and counts (mode, palette,
-- code with bank, nx, ny, y flags) in a table that is written at the end. Evidence tool, MAME only (probe.lua's object RAM bank rule).
-- Env: OT_OUT file, OT_LAST frame cap; route input as tools/gfx/aw_ftap.lua. Output "mode pal code nx ny count first_frame" (code is 18 bits).
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local out = assert(io.open(assert(os.getenv("OT_OUT")), "w"))
local last = tonumber(os.getenv("OT_LAST") or "3000")
local frame = 0
local bank = 0
taps = {}
taps[1] = prog:install_write_tap(0x8040e0, 0x8040e1, "ot_bank", function(o, d, mk) bank = d & 1 end)
local route = os.getenv("CPS2SAT_ROUTE")
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(route) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
local cnt, first = {}, {}
local function finish()
  for k, v in pairs(cnt) do out:write(k, " ", v, " ", first[k], "\n") end
  out:close(); m:exit()
end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame % 3 == 0 then
    local share = bank == 0 and m.memory.shares[":objram1"] or m.memory.shares[":objram2"]
    local mode = prog:read_u16(0xff4104)
    local o = 0
    while o + 8 <= share.size do
      local y, code, attr = share:read_u16(o + 2), share:read_u16(o + 4), share:read_u16(o + 6)
      if (attr & 0xff00) == 0xff00 then break end
      local c = code | (((y >> 13) & 3) << 16)
      local key = string.format("%d %d %d %d %d", mode, attr & 0x1f, c, ((attr >> 8) & 15) + 1, ((attr >> 12) & 15) + 1)
      cnt[key] = (cnt[key] or 0) + 1
      if not first[key] then first[key] = frame end
      o = o + 8
    end
  end
  if frame >= last then finish() end
end)
