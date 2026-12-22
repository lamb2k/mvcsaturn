-- lane screens (2026-11-17): the scroll cells the three layers show on the screens that are not a fight (win quote 12, continue 16, game over 20, score table and attract pages 24), per game mode and stage byte.
-- Replays a route (pad input only, as common_cap.lua) with an optional DIAGNOSTIC hit point schedule (SC_HP, as scr_cap.lua) and stage poke (SC_STAGE). Every SC_STEP frames in a mode of SC_MODES it reads the visible cells of the three layers
-- exactly as saturn/gfx/sat_gfx.c scroll_cells does (the picture's scroll position, 352 x 224 plus a cell, the 64 x 64 map index of each layer, the map base from CPS-A words 1 to 3) and counts (layer, code, attribute) per (mode, stage byte).
-- Only layers the game has enabled are counted (CPS-B word 19 bit 1 + L and CPS-A word 17 bit 1 + L).
-- Writes SC_OUT/cells.txt: "mode stage layer code attr count", and SC_OUT/ids.txt (mode changes). MAME only. env: SC_OUT, SC_ROUTE, SC_BITS, SC_MODES (default 12,16,20,24), SC_STEP (default 8), SC_LAST, SC_HP, SC_STAGE
local m = manager.machine
local prog = m.devices[":maincpu"].spaces["program"]
local out = assert(os.getenv("SC_OUT"))
local step = tonumber(os.getenv("SC_STEP") or "8")
local modes = {}
for e in (os.getenv("SC_MODES") or "12,16,20,24"):gmatch("[^,]+") do modes[tonumber(e)] = true end
local names = {}
for n in assert(os.getenv("SC_BITS")):gmatch("[^;]+") do names[#names + 1] = n end
local fields = {}
for i, n in ipairs(names) do for _, p in pairs(m.ioport.ports) do if p.fields[n] then fields[i] = p.fields[n] end end assert(fields[i], "no field " .. n) end
local steps, last = {}, nil
for l in io.lines(assert(os.getenv("SC_ROUTE"))) do
  local a, b = l:match("^(%d+) (%d+)")
  if a then steps[tonumber(a)] = tonumber(b) else last = tonumber(l:match("^last (%d+)") or "") or last end
end
if os.getenv("SC_LAST") then last = tonumber(os.getenv("SC_LAST")) end
local hp = {}
for e in (os.getenv("SC_HP") or ""):gmatch("[^,]+") do local a, b, c = e:match("(%d+):(%d+):(%d+)"); hp[#hp + 1] = { tonumber(a), tonumber(b), tonumber(c) } end
local stage_poke = tonumber(os.getenv("SC_STAGE") or "")
local gfx = m.memory.shares[":gfxram"]
local ra = m.memory.shares[":cps_a_regs"]
local rb = m.memory.shares[":cps_b_regs"]
local cnt = {}
local frame, f8, pmode = 0, nil, -1
local nl = string.char(10)
cells_cap = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, fl in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then fl:set_value(1) else fl:clear_value() end end end
  local mode = prog:read_u16(0xff4104)
  if stage_poke and mode == 4 and frame >= 2000 then prog:write_u8(0xff4113, stage_poke) end
  if mode == 8 and not f8 then f8 = frame end
  if mode == 8 and f8 then for _, h in ipairs(hp) do if frame - f8 >= h[1] then for _, off in ipairs({ 0x270, 0x27a }) do prog:write_u16(0xff3000 + h[2] * 0x400 + off, h[3]) end end end end
  if modes[mode] and frame % step == 0 then
    local stage = prog:read_u8(0xff4113)
    local lc = rb:read_u16(2 * 19)
    local ae = ra:read_u16(2 * 17)
    for L = 0, 2 do
     if (lc & (2 << L)) ~= 0 and (ae & (2 << L)) ~= 0 then   -- a layer that is not enabled draws nothing (CPS-B layer control word 19, CPS-A word 17: the stage converter's enabled rule)
      local cell = (L == 0) and 8 or ((L == 1) and 16 or 32)
      local ncol, nrow = 352 // cell + 2, 224 // cell + 2
      if L == 0 then ncol, nrow = 46, 30 end
      local wx = ra:read_u16(2 * (6 + 2 * L)) + 64 + 16
      local wy = ra:read_u16(2 * (7 + 2 * L)) + 16
      local c0, r0 = (wx // cell) & 63, (wy // cell) & 63
      local base = (((ra:read_u16(2 * (1 + L)) << 8) & 0x3ffff) & ~0x3fff) >> 1
      for r = 0, nrow - 1 do
        local rr = (r0 + r) & 63
        for c = 0, ncol - 1 do
          local cc = (c0 + c) & 63
          local idx
          if L == 0 then idx = (rr & 0x1f) + (cc << 5) + ((rr & 0x20) << 6)
          elseif L == 1 then idx = (rr & 0x0f) + (cc << 4) + ((rr & 0x30) << 6)
          else idx = (rr & 7) + (cc << 3) + ((rr & 0x38) << 6) end
          local code = gfx:read_u16(2 * (base + idx * 2))
          local attr = gfx:read_u16(2 * (base + idx * 2 + 1)) & 0x1ff
          local key = string.format("%d %d %d %x %x", mode, stage, L + 1, code, attr)
          cnt[key] = (cnt[key] or 0) + 1
        end
      end
     end
    end
  end
  if frame >= last then
    local f = assert(io.open(out .. "/cells.txt", "w"))
    for k, n in pairs(cnt) do f:write(k, " ", n, nl) end
    f:close()
    manager.machine:exit()
  end
end)
