-- effects lane: proof of the draw lists. At every picture boundary (write of 0x8040e0) read the seven object pointer lists of the draw module (counts and arrays relative to A5 = 0xff8000, found in the
-- lifted code at 0x24938..0x249ec) and compare their object set with the objects the draw dispatcher 0x24a08 was entered with since the last boundary. Env EF_OUT, EF_LAST, route as dh_tap.lua.
-- List table: {count word, array end, entry bytes}. Output: totals of pictures, equal sets, lists a subset, extra objects, mean and max objects, and the objects drawn that no list held.
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ops = cpu.spaces["opcodes"]
local out = assert(io.open(assert(os.getenv("EF_OUT")), "w"))
local last = tonumber(os.getenv("EF_LAST") or "4000")
local A5 = 0xff8000
local LISTS = { {0x607e, 0x6588, 6}, {0x6588, 0x68d6, 4}, {0x68d6, 0x6c36, 4}, {0x68d8, 0x6f7e, 4}, {0x68da, 0x72c6, 4}, {0x68dc, 0x760e, 4}, {0x7610, 0x7636, 4} }
local frame, flips = 0, 0
local a0 = cpu.state["A0"]
local drawn = {}
local st = {pics = 0, equal = 0, drawn_not_listed = 0, listed_not_drawn = 0, objs = 0, maxobjs = 0, maxlist = {0, 0, 0, 0, 0, 0, 0}, sumlist = {0, 0, 0, 0, 0, 0, 0}}
taps = {}
taps[1] = ops:install_read_tap(0x24a08, 0x24a09, "el_dr", function(o, d, mk)
  local a = a0.value
  if a >= 0xff3000 and a < 0xff4000 then return end
  drawn[a] = true
end)
taps[2] = prog:install_write_tap(0x8040e0, 0x8040e1, "el_bank", function(o, d, mk)
  flips = flips + 1
  local listed, n = {}, 0
  for li, L in ipairs(LISTS) do
    local cnt = prog:read_u16(A5 + L[1])
    if cnt > 400 then cnt = 400 end
    if cnt > st.maxlist[li] then st.maxlist[li] = cnt end
    st.sumlist[li] = st.sumlist[li] + cnt
    for i = 1, cnt do
      local p = prog:read_u32(A5 + L[2] - L[3] * i)
      if not (p >= 0xff3000 and p < 0xff4000) then listed[p] = true end
    end
  end
  local nd, nl, same = 0, 0, true
  for a in pairs(drawn) do nd = nd + 1; if not listed[a] then st.drawn_not_listed = st.drawn_not_listed + 1; same = false end end
  for a in pairs(listed) do nl = nl + 1; if not drawn[a] then st.listed_not_drawn = st.listed_not_drawn + 1; same = false end end
  st.pics = st.pics + 1; if same then st.equal = st.equal + 1 end
  st.objs = st.objs + nl; if nl > st.maxobjs then st.maxobjs = nl end
  drawn = {}
end)
local route = os.getenv("CPS2SAT_ROUTE")
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(route) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame >= last then
    out:write(string.format("pics %d equal %d drawn_not_listed %d listed_not_drawn %d objs %d max %d\n", st.pics, st.equal, st.drawn_not_listed, st.listed_not_drawn, st.objs, st.maxobjs))
    for li = 1, 7 do out:write(string.format("list %d max %d sum %d\n", li, st.maxlist[li], st.sumlist[li])) end
    out:close(); m:exit()
  end
end)
