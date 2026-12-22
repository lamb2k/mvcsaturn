-- lane romclass (98): MAME 0.289 mvscur1 ROM read site census. Every data read of the program ROM (program space 0 to 0x3fffff, not instruction fetches, which use the
-- opcode space) by the 68000 is booked under the address of the instruction that makes it (state PPC, the start of the running instruction).
-- Env: RC_OUT dir, CPS2SAT_ROUTE (route file as mc_tap.lua), CPS2SAT_ROUTE_BITS ("TAG|name;..."), RC_LAST last machine frame, RC_HI (default 0x3fffff).
-- Output RC_OUT/sites.txt: "pc count first_address min_address max_address first_frame" one line per instruction, hex; RC_OUT/frames.tsv: frame mode every 600 frames.
-- Evidence tool: its output stays outside git (game derived addresses). Control: the sites of the 25 golden routes against tools/build romsites.txt (rc_cmp.py).
local m = manager.machine
local cpu = m.devices[":maincpu"]
local prog = cpu.spaces["program"]
local out = assert(os.getenv("RC_OUT"))
local last = tonumber(os.getenv("RC_LAST") or "4000")
local hi = tonumber(os.getenv("RC_HI") or "0x3fffff")
local ppc = cpu.state[os.getenv("RC_PCNAME") or "CURPC"]
local ncall = 0
local S, V = {}, {}
local frame = 0
tap_rc = prog:install_read_tap(0, hi, "rc_rom", function(off, d, mask)
  ncall = ncall + 1
  local pc = ppc.value & 0xffffff
  local T = S
  if off < 0x100 then T = V end      -- the CPU's own exception vector fetches (0x60 to 0x9f) are booked to the interrupted instruction: kept apart
  local r = T[pc]
  if not r then r = {0, off, off, off, frame}; T[pc] = r end
  r[1] = r[1] + 1
  if off < r[3] then r[3] = off end
  if off > r[4] then r[4] = off end
end)
local steps, fields = {}, {}
for spec in assert(os.getenv("CPS2SAT_ROUTE_BITS")):gmatch("[^;]+") do
  local tag, name = spec:match("^(.-)|(.*)$")
  fields[#fields + 1] = assert(m.ioport.ports[tag].fields[name], "no field " .. name)
end
for l in io.lines(assert(os.getenv("CPS2SAT_ROUTE"))) do local a, b = l:match("^(%d+) (%d+)"); if a then steps[tonumber(a)] = tonumber(b) end end
local fh = assert(io.open(out .. "/frames.tsv", "w"))
local function dump()
  local h = assert(io.open(out .. "/sites.txt", "w"))
  for a, r in pairs(S) do h:write(string.format("%x %d %x %x %x %d\n", a, r[1], r[2], r[3], r[4], r[5])) end
  h:close()
  h = assert(io.open(out .. "/vec.txt", "w"))
  for a, r in pairs(V) do h:write(string.format("%x %d %x %x %x %d\n", a, r[1], r[2], r[3], r[4], r[5])) end
  h:close(); fh:close()
end
fn = emu.add_machine_frame_notifier(function()
  frame = frame + 1
  local w = steps[frame]
  if w then for i, f in ipairs(fields) do if w & (1 << (i - 1)) ~= 0 then f:set_value(1) else f:clear_value() end end end
  if frame % 600 == 0 then fh:write(string.format("%d %d\n", frame, (prog:read_u16(0xff4104) >> 2) & 7)) end
  if frame >= last then dump(); io.stderr:write("rc_tap done calls " .. ncall .. "\n"); m:exit() end
end)
