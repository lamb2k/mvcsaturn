#!/usr/bin/env python3
"""lane screens2 (tools/gfx/yaba_state.py): boot the image in an own Yaba copy, wait for game mode MODE and game frame GF, pause, save_state SLOT, resume, and stop (own pid only).
usage: sstate.py --work W --port P --yaba DIR --mode 4 --gf 1990 --slot 1 [--poke-stage-none]  (EMULATOR)"""
import argparse, os, pathlib, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "kit/tools"))
import yaba_mcp
ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True); ap.add_argument("--port", type=int, required=True); ap.add_argument("--yaba", default="yaba")
ap.add_argument("--mode", type=int, default=4); ap.add_argument("--gf", type=int, default=1990); ap.add_argument("--slot", type=int, default=1)
ap.add_argument("--secs", type=float, default=2400); ap.add_argument("--keep", type=int, default=0, help="leave Yaba running (pid in pids.txt) instead of stopping it")
a = ap.parse_args()
W = pathlib.Path(a.work)
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
syms = {}
for l in subprocess.run([NM, str(W / "rt.elf")], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3: syms[p[2]] = int(p[0], 16)
RAMB, DBG = syms["_RAMB"], syms["_sat_dbg"]
env = {k: v for k, v in os.environ.items() if not k.startswith("YABA_")}
exe = W.parent / a.yaba / "yabasanshiro.exe"   # --work is WORK/w_TAG, the Yaba copy sits in WORK
proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env)
with open(W.parent / "pids.txt", "a") as f: f.write(f"{time.strftime('%H:%M')} sstate.py yaba pid {proc.pid} port {a.port} (own, stopped by the script)\n")
print("pid", proc.pid, flush=True)
try:
    m = yaba_mcp.Mcp(f"http://127.0.0.1:{a.port}/mcp", timeout=120); t0 = time.time()
    while True:
        try: m.initialize(); break
        except Exception:
            if time.time() - t0 > 90: raise
            time.sleep(0.5)
    while int.from_bytes(m.read(DBG, 4, tries=3), "big") != 0x4d564353:
        if time.time() - t0 > a.secs: raise SystemExit("runtime did not start")
        time.sleep(0.5)
    while time.time() - t0 < a.secs:
        mode = m.read(RAMB + 0x4105, 1, tries=3)[0]; gf = int.from_bytes(m.read(RAMB + 0x448a, 2, tries=3), "big")
        if mode == a.mode and gf >= a.gf: break
        time.sleep(0.3)
    print("at mode", mode, "gf", gf, "after", round(time.time() - t0), "s; tools:", m.list_tools(), flush=True)
    m.call("pause")
    print(m.call("save_state", slot=a.slot)[:200], flush=True)
    m.call("resume")
    if a.keep:
        print("left running", flush=True); sys.exit(0)
finally:
    if not a.keep: proc.kill()
