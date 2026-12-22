#!/usr/bin/env python3
"""Run the gfx lane disc in its own Yabasanshiro copy (WORK/yaba, own ini, MCP port 9781), replay a pad sequence by game frame, take stills, read the debug blocks. Tier: EMULATOR.
The game frame is the word at 0xff448a (work RAM image RAMB + 0x448a). Sequence file lines are MAME frames ("<frame> <field> <0|1>", tools/fit/probe.lua format); the game
frame is the MAME frame minus --offset (112 on a fresh NVRAM boot, measured). Pad: the bridge's pad tool (names printed with --tools) or own-window keys if absent.
usage: run_yaba.py --work DIR --secs N [--seq FILE] [--shots g1,g2,..] [--prefix p] [--tools]
Stops only the pid it started."""
import argparse, os, pathlib, subprocess, sys, time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "kit/tools"))
import yaba_mcp  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", default=os.environ.get("MVC_WORK"))
ap.add_argument("--secs", type=float, default=120)
ap.add_argument("--port", type=int, default=9781)
ap.add_argument("--seq", default="")
ap.add_argument("--offset", type=int, default=112)
ap.add_argument("--shots", default="")
ap.add_argument("--prefix", default="y")
ap.add_argument("--scene-shots", action="store_true", help="scene build (-DSAT_GFX_SCENES): one still per scene, taken when it has been drawn for a while")
ap.add_argument("--multi", action="store_true")
ap.add_argument("--nscenes", type=int, default=9)
ap.add_argument("--tools", action="store_true")
ap.add_argument("--dump", default="", help="name=hexaddr:len memory dumps at the end, comma separated")
a = ap.parse_args()
W = pathlib.Path(a.work)
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
syms = {}
for l in subprocess.run([NM, str(W / "rt.elf")], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3:
        syms[p[2]] = int(p[0], 16)
RAMB, DBG, GDBG = syms["_RAMB"], syms["_sat_dbg"], syms["_sat_gfxdbg"]
if yaba_mcp.port_owner(a.port):
    raise SystemExit(f"port {a.port} owned by pid {yaba_mcp.port_owner(a.port)}")
env = {k: v for k, v in os.environ.items() if not k.startswith("YABA_")}
exe = W / "yaba/yabasanshiro.exe"
proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env)
(W / "yaba.claim").write_text(f"lane gfx pid {proc.pid} port {a.port} start {time.ctime()}\n")
print("pid", proc.pid, flush=True)
ev = []
if a.seq:
    for l in open(a.seq):
        t = l.split(None, 1)
        if len(t) == 2 and t[0].isdigit():
            ev.append((int(t[0]) - a.offset, t[1].strip()))
ev.sort()
shots = sorted(int(x) for x in a.shots.split(",") if x)
# Yaba pad keys of the ini copy in WORK/yaba (Qt key codes): Up W, Right D, Down S, Left A, R 6, L 5, Start Enter, A G, B H, C J, X T, Y Y, Z U.
# MvC mapping (saturn/rt/pad.c): X Y Z = buttons 1 to 3, A B C = buttons 4 to 6, Start = 1 Player Start, L = Coin 1.
KEYS = {"P1 Up": 87, "P1 Right": 68, "P1 Down": 83, "P1 Left": 65, "Coin 1": 53, "1 Player Start": 16777220, "P1 Button 1": 84, "P1 Button 2": 89, "P1 Button 3": 85,
        "P1 Button 4": 71, "P1 Button 5": 72, "P1 Button 6": 74}
FIELDS = "magic stage vblanks ticks_irq task_runs idle_passes fatal fatal_detail exc_pc exc_pr last_new_task nofn opx_miss gfx_handed gfx_done gfx_frames gfx_cmds gfx_missing ioread_unk iowrite_unk pad_raw".split()
GF = "draws abandoned uploads refused refused_cmds cmds_last cmds_max ticks_last ticks_max flagged art_tiles nmiss".split() + [f"miss{i}" for i in range(16)] + "scroll_pack scroll_missing names_written v1_started v1_shown v1_waits v1_cef_asked v1_cef_forced v1_replots v2_retries v2_skips edsr_or edsr_last edsr_slave yaba_shim scene scene_loaded scene_draws".split()
try:
    m = yaba_mcp.Mcp(f"http://127.0.0.1:{a.port}/mcp")
    t0 = time.time()
    while True:
        try:
            m.initialize(); break
        except Exception:
            if time.time() - t0 > 120: raise
            time.sleep(0.5)
    tools = m.list_tools()
    print("tools", tools, flush=True)
    if a.tools:
        raise SystemExit
    held = set()
    lastp = 0
    ei = si = 0
    sdone = set(); nscenes = a.nscenes
    t1 = time.time()
    while time.time() - t1 < a.secs:
        try:
            gf = int.from_bytes(m.read(RAMB + 0x448a, 2, tries=3), "big")
        except Exception as e:
            print("read fail", e, flush=True); continue
        while ei < len(ev) and gf >= ev[ei][0]:
            name, val = ev[ei][1].rsplit(None, 1)
            if name in KEYS:
                (held.add if val == "1" else held.discard)(KEYS[name])
                m.call("pad_set", keys=sorted(held))
            print(f"game {gf} edge {ev[ei][0]} {name} {val}", flush=True)
            ei += 1
        while si < len(shots) and gf >= shots[si]:
            m.call("pause")
            gf2 = int.from_bytes(m.read(RAMB + 0x448a, 2, tries=3), "big")
            r = m.call("framebuffer_screenshot", path=str(W / f"{a.prefix}_g{shots[si]:05d}_at{gf2}.png"))
            m.call("resume")
            print("shot", shots[si], "at", gf, r[:80], flush=True); si += 1
        if a.scene_shots:
            g2 = {n: int.from_bytes(m.read(GDBG + 4 * (GF.index(n)), 4, tries=3), "big") for n in ("scene", "scene_loaded", "scene_draws")}
            win = [w for w in (60, 100, 150, 300, 500) if w <= g2["scene_draws"] < w + 40]
            key = (g2["scene"], win[0] if (a.multi and win) else 0)
            if g2["scene_loaded"] and (win if a.multi else 60 <= g2["scene_draws"] < 140) and key not in sdone:
                m.call("pause")
                m.call("framebuffer_screenshot", path=str(W / f"{a.prefix}_scene{g2['scene']}{'_w%d' % key[1] if a.multi else ''}.png"))
                m.call("resume")
                sdone.add(key); print("scene shot", key, flush=True)
                if len(sdone) >= nscenes: break
        if time.time() - lastp > 2:
            lastp = time.time()
            d = {n: int.from_bytes(m.read(DBG + 4 * i, 4, tries=3), "big") for i, n in enumerate(FIELDS)}
            g = {n: int.from_bytes(m.read(GDBG + 4 * i, 4, tries=3), "big") for i, n in enumerate(GF)}
            print(f"t={time.time()-t1:.0f} gf={gf} vb={d['vblanks']} fatal={d['fatal']:x}/{d['fatal_detail']:x} nofn={d['nofn']:x} cmds={d['gfx_cmds']} done={d['gfx_done']} draws={g['draws']} aband={g['abandoned']} up={g['uploads']} refused={g['refused']} miss={g['nmiss']} v1={g['v1_started']}/{g['v1_shown']}/{g['v1_waits']}/{g['v1_cef_asked']}/{g['v1_cef_forced']}/{g['v1_replots']} edsr={g['edsr_or']:x}/{g['edsr_last']:x}/{g['edsr_slave']:x} shim={g['yaba_shim']} opx={d['opx_miss']:x} exc={d['exc_pc']:x} ticks={g['ticks_last']}/{g['ticks_max']} cmdmax={g['cmds_max']} scr={g['scroll_pack']} names={g['names_written']} smiss={g['scroll_missing']}", flush=True)
            if g["nmiss"]:
                print("  missing tiles", [hex(g[f"miss{i}"]) for i in range(min(g["nmiss"], 16))], flush=True)
            if d["fatal"]:
                print('  recs', m.read(RAMB + 0x80, 0x80).hex(' '), flush=True)
                print('  dbg', {k: hex(v) for k, v in d.items()}, flush=True)
                m.call("framebuffer_screenshot", path=str(W / f"{a.prefix}_fatal.png")); break
finally:
    proc.kill()
    (W / "yaba.claim").unlink(missing_ok=True)
