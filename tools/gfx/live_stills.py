#!/usr/bin/env python3
"""Stills of the live Saturn game (own Yaba copy, no held runtime) labelled by game state, for still pairs by game mode and game frame counter instead of wall clock (lane gfx 2). Tier: EMULATOR.
The run polls the game mode (0xff4105) and frame counter (0xff448a) over the MCP bridge. Every STEP game frames it pauses the emulator, reads the state again, takes the screenshot, resumes.
Writes OUT/sat_<n>.png and OUT/index.json: [{n, mode, gf, vblank, stage, mode_start_gf, png}]. Stops after UNTIL game frames in mode 8, or at --secs. Starts and stops only its own Yaba pid.
usage: live_stills.py --out DIR [--step 12] [--until 260] [--secs 420] [--port 9791] [--work DIR]"""
import argparse, json, os, pathlib, subprocess, sys, time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "kit/tools"))
import yaba_mcp  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", default=os.environ.get("MVC_WORK"))
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=9791)
ap.add_argument("--step", type=int, default=12)
ap.add_argument("--until", type=int, default=260, help="stop this many game frames after the fight (mode 8) begins")
ap.add_argument("--secs", type=float, default=420)
ap.add_argument("--poke-stage", type=int, default=-1, help="DIAGNOSTIC: from --poke-gf on, in mode 4, write this stage id to the game's stage bytes (0xff4113, 0xff4160) so the Saturn fights on the stage MAME fights on; labelled in index.json")
ap.add_argument("--poke-gf", type=int, default=2000)
ap.add_argument("--first", type=int, default=0, help="first game frame to take stills at")
a = ap.parse_args()
W, OUT = pathlib.Path(a.work), pathlib.Path(a.out)
OUT.mkdir(parents=True, exist_ok=True)
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
syms = {}
for l in subprocess.run([NM, str(W / "rt.elf")], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3:
        syms[p[2]] = int(p[0], 16)
RAMB, DBG, GD = syms["_RAMB"], syms["_sat_dbg"], syms["_sat_gfxdbg"]
if yaba_mcp.port_owner(a.port):
    raise SystemExit(f"port {a.port} is owned by pid {yaba_mcp.port_owner(a.port)}")
env = {k: v for k, v in os.environ.items() if not k.startswith("YABA_")}
exe = W / "yaba/yabasanshiro.exe"
proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env)
(W / "yaba.claim").write_text(f"lane gfx2 live_stills pid {proc.pid} port {a.port} start {time.ctime()}\n")
with open(W / "pids.txt", "a") as f:
    f.write(f"{time.strftime('%H:%M')} live_stills yaba pid {proc.pid} port {a.port} (own, stopped by the script)\n")
print("pid", proc.pid, flush=True)
idx = []
try:
    m = yaba_mcp.Mcp(f"http://127.0.0.1:{a.port}/mcp")
    t0 = time.time()
    while True:
        try:
            m.initialize(); break
        except Exception:
            if time.time() - t0 > 90: raise
            time.sleep(0.5)

    def state():
        g = m.read(RAMB + 0x4100, 16, tries=3)
        gf = int.from_bytes(m.read(RAMB + 0x448a, 2, tries=3), "big")
        vb = int.from_bytes(m.read(DBG + 8, 4, tries=3), "big")
        return g[5], gf, vb, m.read(RAMB + 0x4113, 1, tries=3)[0]
    while int.from_bytes(m.read(DBG, 4, tries=3), "big") != 0x4d564353:
        if time.time() - t0 > a.secs: raise SystemExit("runtime did not start")
        time.sleep(0.5)
    last_mode, mode_start, nxt, n, f8 = -1, 0, a.first, 0, None
    while time.time() - t0 < a.secs:
        mode, gf, vb, st = state()
        if mode != last_mode:
            mode_start, last_mode = gf, mode
            print(f"mode {mode:x} at game frame {gf} vblank {vb}", flush=True)
            if mode == 8 and f8 is None: f8 = gf
        if f8 is not None and gf - f8 > a.until: break
        if a.poke_stage >= 0 and mode == 4 and gf >= a.poke_gf:
            m.write(RAMB + 0x4113, bytes([a.poke_stage]))      # the stage id byte only: 0xff4160 is the round number of the stage card, poking it stops the game reaching the fight
        if gf >= nxt:
            m.call("pause")
            mode, gf, vb, st = state()
            if mode != last_mode:
                mode_start, last_mode = gf, mode
                if mode == 8 and f8 is None: f8 = gf
            png = OUT / f"sat_{n:04d}.png"
            m.call("framebuffer_screenshot", path=str(png))
            gd = m.read(GD, 4 * 84, tries=3)
            gx = [int.from_bytes(gd[4 * i:4 * i + 4], "big") for i in range(84)]
            m.call("resume")
            pk = m.read(RAMB + 0x40b0, 8, tries=3)
            idx.append(dict(n=n, mode=mode, gf=gf, vblank=vb, stage=st, picks=[pk[1], pk[3], pk[5], pk[7]], card=m.read(RAMB + 0x4160, 1, tries=3)[0], disc=gx[70], chr_loaded=gx[71], chr_refused=gx[72], chr_fail=gx[73], inf_ticks=gx[79], copy_ticks=gx[80], inf_bytes=gx[81], ticks_max=gx[8], cmds_max=gx[6], mode_start_gf=mode_start, png=png.name, draws=gx[0], pack_loads=gx[46], pack_fail=gx[47], pack_id=gx[49], scroll_missing=gx[29], nmiss=gx[11], nmiss_total=gx[51], smiss=[f"L{(v >> 24) + 1}:{v & 0xffff:x}" for v in gx[53:53 + min(gx[52], 16)]], pack_loads_done=gx[46]))
            n += 1; nxt = gf + a.step
        else:
            time.sleep(0.02)
    (OUT / "index.json").write_text(json.dumps(idx, indent=0))
    if "_sat_gfx_ev" in syms:   # event log of the pack, store and character jobs: [game frame, kind, arg]; kinds 1 file open, 2 stored, 3 inflate start, 4 pack complete, 5 char loaded, 6 char refused, 7 char failed, 8 char open
        ne = min(int.from_bytes(m.read(GD + 4 * 76, 4, tries=3), "big"), 64)
        evb = m.read(syms["_sat_gfx_ev"], 12 * ne, tries=3) if ne else b""
        (OUT / "events.json").write_text(json.dumps([[int.from_bytes(evb[12 * i + 4 * j:12 * i + 4 * j + 4], "big") for j in range(3)] for i in range(ne)]))
    nb = int.from_bytes(m.read(GD + 4 * 69, 4, tries=3), "big")
    big = m.read(syms["_sat_gfx_big"], 4 * min(nb, 2048), tries=3) if nb else b""
    (OUT / "missing_tiles.txt").write_text("\n".join("%x" % int.from_bytes(big[4 * i:4 * i + 4], "big") for i in range(len(big) // 4)) + "\n")
    nx = int.from_bytes(m.read(GD + 4 * 78, 4, tries=3), "big")
    if nx and "_sat_gfx_smx" in syms:
        xb = m.read(syms["_sat_gfx_smx"], 4 * min(nx, 1024), tries=3)
        words = [int.from_bytes(xb[4 * i:4 * i + 4], "big") for i in range(len(xb) // 4)]
        (OUT / "missing_cells.txt").write_text("\n".join("L%d S%x %x g%d" % ((v >> 30) + 1, (v >> 16) & 0x1ff, v & 0xffff, (v >> 25) & 0x1f) for v in words) + "\n")
    dbg = [int.from_bytes(m.read(DBG + 4 * i, 4, tries=3), "big") for i in range(12)]
    ovr = {"vblanks": dbg[2], "fatal": dbg[6], "fatal_detail": dbg[7], "nofn": dbg[11]}
    if "_sat_ovl" in syms:   # demand loaded code overlays (lane demand): counters {clock, calls, loads, evicts, fail, ticks, maxticks, maxdepth, depth}, residency, and the load log {vblank, group | slot << 8 | evicted << 16, ticks, load number}
        ob = m.read(syms["_sat_ovl"], 4 * 9 + 8 + 24, tries=3)
        ov = [int.from_bytes(ob[4 * i:4 * i + 4], "big") for i in range(9)]
        nl = min(ov[2], 256)
        lb = m.read(syms["_sat_ovl_log"], 16 * nl, tries=3) if nl else b""
        ovr.update(dict(zip("clock calls loads evicts fail ticks maxticks maxdepth depth".split(), ov)), res=list(ob[36:44]), log=[[int.from_bytes(lb[16 * i + 4 * j:16 * i + 4 * j + 4], "big") for j in range(4)] for i in range(nl)])
    (OUT / "ovl.json").write_text(json.dumps(ovr))
    print("overlay and runtime state:", {k: v for k, v in ovr.items() if k != "log"}, flush=True)
    print("sprite tile codes missing from the art pack:", nb, "scroll cells missing from the packs:", nx, flush=True)
    print("stills", len(idx), flush=True)
finally:
    proc.kill()
    (W / "yaba.claim").unlink(missing_ok=True)
