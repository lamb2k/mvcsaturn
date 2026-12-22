#!/usr/bin/env python3
"""Run the platform disc in this lane's own Yabasanshiro copy (WORK/yaba, own yabause.ini beside the exe, MCP port 9761) for a bounded time. Tier: EMULATOR.
Reads the runtime's debug block (sat_dbg) and the game's mode/frame words over MCP every few seconds, takes screenshots, stops only the pid it started.
usage: yaba_run.py [--work DIR] [--secs N] [--shots a.png,b.png] [--shot-at S,S]"""
import argparse, os, pathlib, subprocess, sys, time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "kit/tools"))
import yaba_mcp  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", default=os.environ.get("MVC_WORK"))
ap.add_argument("--secs", type=float, default=60)
ap.add_argument("--port", type=int, default=int(os.environ.get("YABA_MCP_PORT_RT", "9761")))
ap.add_argument("--shot-at", default="")
ap.add_argument("--dump-ram", default="")
ap.add_argument("--prefix", default="shot")
ap.add_argument("--seq", default="", help="route .seq file (frame, input name, 0/1) played as pad_set calls keyed to the game frame counter (0xff448a) plus --seq-offset")
ap.add_argument("--seq-offset", type=int, default=90, help="MAME frames from power-on minus game frames: the game takes its first vblank interrupt about 90 frames after power-on")
ap.add_argument("--until-vblanks", type=int, default=0, help="stop when the runtime has taken this many vblanks (a run of a whole golden route on a build with --inscript)")
ap.add_argument("--keep-going", action="store_true", help="do not stop at a fatal stop: keep the run until --secs (discovery builds)")
a = ap.parse_args()
WORK = pathlib.Path(a.work)
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
syms = {}
for l in subprocess.run([NM, str(WORK / "rt.elf")], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3:
        syms[p[2]] = int(p[0], 16)
DBG, RAMB = syms["_sat_dbg"], syms["_RAMB"]
F = "magic stage vblanks ticks_irq task_runs idle_passes fatal fatal_detail exc_pc exc_pr last_new_task nofn opx_miss gfx_handed gfx_done gfx_frames gfx_cmds gfx_missing ioread_unk iowrite_unk pad_raw disp_site raster_irqs raster_line raster_missed f564_pc raster_dt vblank_dt".split()
# Saturn pad keys in the Yaba ini of this lane (Qt key codes of port 1); the runtime maps X Y Z to punches 1..3, A B C to kicks 4..6, Start to 1P start, L to coin 1
KEYS = {"Up": 87, "Right": 68, "Down": 83, "Left": 65, "R": 54, "L": 53, "Start": 16777220, "A": 71, "B": 72, "C": 74, "X": 84, "Y": 89, "Z": 85}
SEQNAME = {"Coin 1": "L", "1 Player Start": "Start", "P1 Button 1": "X", "P1 Button 2": "Y", "P1 Button 3": "Z", "P1 Button 4": "A", "P1 Button 5": "B", "P1 Button 6": "C",
           "P1 Up": "Up", "P1 Down": "Down", "P1 Left": "Left", "P1 Right": "Right"}
seq = []
if a.seq:
    for l in open(a.seq):
        l = l.split("#")[0].strip()
        if l:
            f, rest = l.split(None, 1)
            nm, v = rest.rsplit(None, 1)
            if nm in SEQNAME:
                seq.append((int(f) - a.seq_offset, SEQNAME[nm], int(v)))
    seq.sort()
held, si = set(), 0
if yaba_mcp.port_owner(a.port):
    raise SystemExit(f"port {a.port} is owned by pid {yaba_mcp.port_owner(a.port)}; pick another")
env = {k: v for k, v in os.environ.items() if not k.startswith("YABA_")}
exe = WORK / "yaba/yabasanshiro.exe"
proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env)
(WORK / "yaba.claim").write_text(f"lane platform pid {proc.pid} port {a.port} start {time.ctime()}\n")
print("pid", proc.pid, flush=True)
shots = sorted(float(x) for x in a.shot_at.split(",") if x)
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
    last = ""
    nxt = 0
    nxt5 = -1
    lastmiss = -1
    while time.time() - t0 < a.secs:
        time.sleep(0.25)
        t = time.time() - t0
        try:
            b = m.read(DBG, 4 * len(F), tries=3)
            g = m.read(RAMB + 0x4100, 16, tries=3)
        except Exception as e:
            print("read fail", e); continue
        d = {n: int.from_bytes(b[4 * i:4 * i + 4], "big") for i, n in enumerate(F)}
        mode, frame = int.from_bytes(g[4:6], "big"), int.from_bytes(m.read(RAMB + 0x448a, 2, tries=3), "big")
        if si < len(seq) and seq[si][0] <= frame:   # one event per poll (about 7 game frames): a press is held at least one poll
            _, nm, v = seq[si]
            (held.add if v else held.discard)(nm)
            m.call("pad_set", keys=sorted(KEYS[k] for k in held))
            print(f"pad frame {frame} {nm} {v}", flush=True)
            si += 1
        s = " ".join(f"{k}={d[k]:x}" for k in ("magic", "stage", "vblanks", "ticks_irq", "task_runs", "idle_passes", "fatal", "fatal_detail", "exc_pc", "nofn", "opx_miss", "raster_irqs", "raster_line", "raster_dt", "vblank_dt", "gfx_frames", "gfx_handed", "gfx_done", "gfx_cmds", "pad_raw")) + f" mode={mode:x} frame={frame:x} f950={m.read(RAMB + 0xf950, 16, tries=3).hex()}"
        if s != last and (True):
            nxt5 = int(t) // 5
            print(round(t), s, flush=True); last = s
        while nxt < len(shots) and t >= shots[nxt]:
            print(m.call("framebuffer_screenshot", path=str(WORK / f"{a.prefix}{int(shots[nxt])}.png")), flush=True); nxt += 1
        if "_sat_miss_n" in syms and int(t) % 10 == 0 and int(t) != lastmiss:
            lastmiss = int(t)
            n = int.from_bytes(m.read(syms["_sat_miss_n"], 4, tries=3), "big")
            lst = [int.from_bytes(m.read(syms["_sat_miss"] + 4 * i, 4, tries=3), "big") for i in range(min(n, 64))]
            pathlib.Path(WORK / "miss.txt").write_text(" ".join(f"{x:x}" for x in lst))
            print("miss", n, flush=True)
        if a.until_vblanks and (d["vblanks"] >= a.until_vblanks or (d["fatal"] and a.keep_going)):
            lastmiss = -1
            n = int.from_bytes(m.read(syms["_sat_miss_n"], 4, tries=3), "big") if "_sat_miss_n" in syms else 0
            lst = [int.from_bytes(m.read(syms["_sat_miss"] + 4 * i, 4, tries=3), "big") for i in range(min(n, 64))] if n else []
            pathlib.Path(WORK / "miss.txt").write_text(" ".join(f"{x:x}" for x in lst))
            bn = int.from_bytes(m.read(syms["_sat_badj_n"], 4, tries=3), "big") if "_sat_badj_n" in syms else 0
            bl = [int.from_bytes(m.read(syms["_sat_badj"] + 4 * i, 4, tries=3), "big") for i in range(min(bn, 16))] if bn else []
            pathlib.Path(WORK / "badj.txt").write_text(" ".join(f"{x:x}" for x in bl))
            if "_sat_evl_n" in syms:
                en = int.from_bytes(m.read(syms["_sat_evl_n"], 4, tries=3), "big")
                ev = [[int.from_bytes(m.read(syms["_sat_evl"] + 20 * i + 4 * j, 4, tries=3), "big") for j in range(5)] for i in range(min(en, 24))]
                pathlib.Path(WORK / "evl.txt").write_text(chr(10).join(f"vblank {e[0]} {'miss' if e[1] == 1 else 'badjump'} {e[2]:x} d0 {e[3]:x} a6 {e[4]:x}" for e in ev) + chr(10))
                print("event log", en, "first:", " ".join(f"[{e[0]} {'miss' if e[1] == 1 else 'bad'} {e[2]:x}]" for e in ev[:6]), flush=True)
            if "_sat_bad_regs" in syms and bn:
                rg = m.read(syms["_sat_bad_regs"], 64, tries=3)
                print("regs at first bad jump: " + " ".join(f"{'d' if i < 8 else 'a'}{i % 8}={int.from_bytes(rg[4 * i:4 * i + 4], 'big'):x}" for i in range(16)), flush=True)
            print("bad jump sites", bn, " ".join(f"{x:x}" for x in bl), flush=True)
            print("until reached: vblanks", d["vblanks"], "misses", n, " ".join(f"{x:x}" for x in lst), "fatal", d["fatal"], flush=True)
            break
        if d["fatal"] and not a.keep_going:
            time.sleep(2)
            if a.dump_ram:
                buf = b"".join(m.read(RAMB + o, 0x1000, tries=5) for o in range(0, 0x10000, 0x1000))
                pathlib.Path(a.dump_ram).write_bytes(buf)
            c = m.read(syms["_sat_cpu"], 4 * 21, tries=5)
            w = [int.from_bytes(c[4 * i:4 * i + 4], "big") for i in range(21)]
            print("cpu at fatal: " + " ".join(f"d{i}={w[i]:x}" for i in range(8)) + " " + " ".join(f"a{i}={w[8 + i]:x}" for i in range(8)) + f" disp_site={d['disp_site']:x}", flush=True)
            print(m.call("framebuffer_screenshot", path=str(WORK / f"{a.prefix}_fatal.png")), flush=True)
            break
finally:
    proc.kill()
    (WORK / "yaba.claim").unlink(missing_ok=True)
