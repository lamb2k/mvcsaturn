#!/usr/bin/env python3
"""Run the probe disc in this lane's own Yabasanshiro copy and read the results block over MCP. Tier: EMULATOR.
Own copy: <work>/yaba with its own yabause.ini beside the exe (Qt reads it there; CdRomISO, Cartridge\Type=7, Debug\McpServerPort), own MCP port (default 9747; the owner pid on it is checked first).
usage: yaba_run.py [--secs N] [--shot FILE] [--out results.bin] [--keep]   stops only the pid it started."""
import argparse, os, pathlib, subprocess, sys, time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "kit/tools"))
import yaba_mcp  # noqa: E402

WORK = pathlib.Path(os.environ.get("MVC_WORK", str(REPO.parents[1] / "work/probe")))
RES = 0x060F0000
ap = argparse.ArgumentParser()
ap.add_argument("--secs", type=float, default=240)
ap.add_argument("--port", type=int, default=9747)
ap.add_argument("--shot", default="")
ap.add_argument("--out", default=str(WORK / "results.bin"))
ap.add_argument("--wait-stage", type=int, default=9)
a = ap.parse_args()
if yaba_mcp.port_owner(a.port):
    raise SystemExit(f"port {a.port} is owned by pid {yaba_mcp.port_owner(a.port)}; pick another")
env = dict(os.environ)
for k in list(env):
    if k.startswith("YABA_"):
        del env[k]
exe = WORK / "yaba/yabasanshiro.exe"
proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env)
(WORK / "yaba.claim").write_text(f"lane probe pid {proc.pid} port {a.port} start {time.ctime()}\n")
print("pid", proc.pid, flush=True)
try:
    m = yaba_mcp.Mcp(f"http://127.0.0.1:{a.port}/mcp")
    t0 = time.time()
    while True:
        try:
            m.initialize(); break
        except Exception:
            if time.time() - t0 > 90: raise
            time.sleep(0.5)
    print("mcp up after", round(time.time() - t0), "s", flush=True)
    last = None
    while time.time() - t0 < a.secs:
        time.sleep(3)
        try:
            h = m.read(RES, 16, tries=3)
        except Exception as e:
            print("read fail", e); continue
        if h[:4] != b"MVCP":
            if os.environ.get('DBG'): print('hdr', h.hex())
            continue
        n = int.from_bytes(h[12:16], "big")
        blk = m.read(RES, 32 + 8 * n, tries=20)
        st = [int.from_bytes(blk[32 + 8 * i:36 + 8 * i], "big") for i in range(n)]
        stage = None
        for i in range(n):
            if st[i] == 5: stage = int.from_bytes(blk[36 + 8 * i:40 + 8 * i], "big")
        if (n, stage) != last:
            print(round(time.time() - t0), "entries", n, "stage", stage, flush=True); last = (n, stage)
        pathlib.Path(a.out).with_suffix(".partial").write_bytes(blk)
        if stage == a.wait_stage:
            pathlib.Path(a.out).write_bytes(blk)
            if a.shot:
                print(m.call("framebuffer_screenshot", path=a.shot))
            break
finally:
    proc.kill()
    (WORK / "yaba.claim").unlink(missing_ok=True)
