"""Assemble M16 cache experiments. Work on copies of link sections only."""
import argparse
import os
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
# Build address, entry symbol and SHA-256 of the assembled .text including padding.
TRIALS = {
    "demand_slot": (0x06026B84, "entry", "5f8984c539118b23b19c04eb56e17fecc3a0c25cbae6f217c96aa61d696b30cb"),
    "full_slots": (0x06026B84, "entry", "fc578d28e10a08044a90cb82094e212126400a510f44191c36940b174618bfd6"),
    "scanfirst": (0x06026B84, "entry", "32ab4566829774ed8ae1d6ad82b1914b15360013e745ab48dfc65a96efe5fb7f"),
    "savefirst": (0x06026B84, "entry", "394d63074ff18b3020cd6baef6f9d162312bf89eaba6dc7ec0e5df35566ffa1e"),
    "probe": (0x06026B84, "entry", "cd46035cd0d3186c649a7a1445b8866f0c80357a77597e6a5bf330db39f3bcc7"),
    "admit": (0x06026B84, "entry", "b41a933d6e810135a9d35a86253be3d22122320286b20ba3b34408ca07110972"),
    "scan": (0x06026B84, "entry", "71eb1069487e3445b78fd902d5a27dff8efbb87e18ed2f7fdb9befe14c3a83e1"),
    "tail": (0x06026B84, "entry", "49275e8031f56eae3413bbc711f84e3a519ea865f2cc65f8d38183a8a198975d"),
    "discard": (0x06010A00, "entry", "fb8f2ec69f1b40633711236721f4d902f46a956fb44033724c311c4cbe0aff84"),
    "span": (0x06010A00, "entry", "ad3ac9b325c220f13808194a42c7585cfdcfab01fafbd2167ef4182c5e1db4ea"),
    "epoch": (0x0603E310, "entry", "3d36a59660a7198b2e118032179363fc13f1b43afd1176ade6ed374ae670096f"),
    "save": (0x0600F1C0, "redirect", "3236761540fb6ee52309c889b5a145c7d43e4d79541b96614b15fa1b6f14efdc"),
    "cost": (0x06026B84, "entry", "3a0cfc7d02d22e1eab631491bbbe403000527edeaca56e3f20ff3b0a7458a87b"),
    "guard": (0x06026B84, "entry", "8e8ce84039cd78f30e6f3c3e19136f9aefbadbff92669b33cff4821cf8d5c5ef"),
    "linear": (0x060108D0, "entry", "b6af59a8c4780a19d620442f39741cbc41e929fb0005202398697c33fe214203"),
    "bands": (0x060108D0, "entry", "12aa0820b79ea0ec20ea526479a139c9946311942aee7ba0af1ac0fe3c16c5d3"),
}
# All trials use the original release layout, including the data counters.
SYMBOLS = {
    "_keep_ctr": 0x002D5018, "_rk_ctr": 0x002D4D34,
    "_keep_store": 0x0600F5A0, "_rk_room": 0x0603E2E8,
    "_stage_wake": 0x0600F1F4,
}


def assemble(name, compiler):
    address, entry, digest = TRIALS[name]
    tools = Path(compiler).resolve() / "sh-elf" / "bin"
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join((str(tools.parents[1] / "bin"), str(tools), env.get("PATH", "")))
    with TemporaryDirectory() as tmp:
        def run(tool, *args):
            subprocess.run([tools / (tool + ".exe"), *args], cwd=tmp, env=env, check=True)
        source, flags, link = name, [], []
        if name in ("scanfirst", "savefirst"):
            source = "first_slot"
            flags = ["--defsym", "ENABLE=" + str(int(name == "savefirst"))]
        elif name in ("probe", "admit"):
            source = "admit"
            flags = ["--defsym", "ENABLE=" + str(int(name == "admit"))]
        elif name in ("scan", "tail"):
            source = "tail"
            flags = ["--defsym", "KEEP=" + str(int(name == "tail"))]
        elif name in ("discard", "span"):
            source = "span"
            flags = ["--defsym", "KEEP=" + str(int(name == "span"))]
            link = ["--section-start=.trial=0x06026b84"]
        elif name in ("cost", "guard"):
            source = "turn"
            flags = ["--defsym", "ENABLE=" + str(int(name == "guard"))]
        elif name in ("linear", "bands"):
            source = "bands"
            flags = ["--defsym", "MASK=" + ("32" if name == "bands" else "0")]
        run("as", "-big", "--isa=sh2", *flags, "-o", "trial.o", HERE / (source + ".s"))
        run("ld", "-Ttext=" + hex(address), *link, "-e", entry, "-o", "trial.elf", "trial.o")
        run("objcopy", "-j", ".text", "-O", "binary", "trial.elf", "text.bin")
        code = (Path(tmp) / "text.bin").read_bytes()
        if source == "span":
            run("objcopy", "-j", ".trial", "-O", "binary", "trial.elf", "helper.bin")
            code += (Path(tmp) / "helper.bin").read_bytes()
    if sha256(code).hexdigest() != digest:
        raise ValueError("Unexpected assembly output for " + name)
    return code


def experiment(sections, symbols, name, compiler, *, slot_cart=None):
    """Return a separate link_m12 section map. Reject different builds and stacked edits."""
    for symbol, expected in SYMBOLS.items():
        if symbols.get(symbol) != expected:
            raise ValueError("M16 symbol mismatch for " + symbol)
    base, block = sections[".blk_k"]
    origin, runtime = sections[".hw"]
    if base != 0x0600F1C0 or sha256(block).hexdigest() != (
        "8559e965d9826e0f89ffce06feee3a621fc0f7b10729d2556556065fccce790b"
    ):
        raise ValueError("Expected the unmodified M16 program cache")
    if origin != 0x06014000 or sha256(runtime).hexdigest() != (
        "2150d4c46bfd2e33770c9d38ce54a7a9c14914dc47234c6f5bee86af49315f42"
    ):
        raise ValueError("Expected the unmodified M16 runtime")
    support, data = sections[".sup"]
    if support != 0x06010600 or sha256(data).hexdigest() != (
        "55235103b31287fb16684eafb9aab3a8105319d91ab443b532fbda712f9cdf81"
    ):
        raise ValueError("Expected the unmodified M16 support section")
    code = assemble(name, compiler)
    result = sections.copy()
    first_slot = name in ("scanfirst", "savefirst")
    if first_slot:
        from slot_trial import RESULT
        if slot_cart is None or sha256(slot_cart).hexdigest() != RESULT:
            raise ValueError("First-read slot experiments require the verified slot_copy cartridge")
    elif slot_cart is not None:
        raise ValueError("Unexpected slot_copy cartridge")
    if name in ("full_slots", "demand_slot"):
        if tuple(symbols.get(k) for k in (
            "_mvc_ovl_tick", "_sat_ovl_res", "_mvc_slot_pick", "_mvc_intro_overlay"
        )) != (0x06016C40, 0x06019B04, 0x060227B4, 0x06019AFC):
            raise ValueError("Unexpected asynchronous slot selector")
        # Each arm redirects only its own caller. The two share padding.
        if name == "demand_slot":
            if (symbols.get("_mvc_ovl_call"), symbols.get("_ovl_pick1")) != (0x06016738, 0x060145B8):
                raise ValueError("Unexpected synchronous slot selector")
            cart, image = sections[".cart0"]
            if cart != 0x02460000 or sha256(image).hexdigest() != (
                "61b6dc1135154168366a4faf7f3928d361b9284182823215dc3ed293d8967fd2"
            ):
                raise ValueError("Expected the stock group table")
            if image[0xe9fc+14] != 0 or image[0xeaec+28:0xeaec+30] != bytes.fromhex("02f1"):
                raise ValueError("Unexpected group 14 kind or size")
            target, caller, size = 0x06016AD4, 0x0601698C, 60
        else:
            target, caller, size = 0x06016E5C, 0x06016D40, 40
        literal = target - origin
        users = []
        for pc in range(literal - 1024, literal, 2):
            word = int.from_bytes(runtime[pc:pc+2], "big")
            if word >> 12 == 13 and ((pc + 4) & ~3) + 4 * (word & 255) == literal:
                users.append(origin + pc)
        if users != [caller] or runtime[literal:literal+4] != bytes.fromhex("060227b4"):
            raise ValueError("Unexpected picker references")
        address = TRIALS[name][0]
        pos = address - origin
        if len(code) != size or runtime[pos:pos+148] != bytes(148):
            raise ValueError("Invalid slot selector space")
        buf = bytearray(runtime)
        buf[literal:literal+4] = address.to_bytes(4, "big")
        buf[pos:pos+len(code)] = code
        result[".hw"] = origin, bytes(buf)
    elif first_slot or name in ("probe", "admit"):
        low, image = sections[".lw"]
        if low != 0x00259000 or sha256(image).hexdigest() != (
            "2ae5285d6891bab97213ced305804e06072bcd7c69b9bc6fb83ea45a3d2b5d9b"
        ):
            raise ValueError("Expected the unmodified M16 low RAM image")
        if tuple(symbols.get(k) for k in (
            "_keep_run", "_keep", "_RAMB", "_ovr_slot", "_ovl_group"
        )) != (0x0600F434, 0x002D4D98, 0x060BF180, 0x0028C2AC, 0x0028E450):
            raise ValueError("Unexpected program loader layout")
        address = TRIALS[name][0]
        pos = address - origin
        if runtime[pos:pos + 148] != bytes(148) or len(code) != (144 if first_slot else 124):
            raise ValueError("No room for first-read helper")
        # After ovl_done. Keep the original slot check and keep_store call.
        start = 0x0028E56E - low
        if image[start:start + 10] != bytes.fromhex("2008892dd037400b6483"):
            raise ValueError("Unexpected program save decision")
        jump = bytes.fromhex("d101412b0009") + address.to_bytes(4, "big")
        result[".lw"] = low, image[:start] + jump + image[start + 10:]
        result[".hw"] = origin, runtime[:pos] + code + runtime[pos + len(code):]
    elif name in ("scan", "tail"):
        if tuple(symbols.get(k) for k in (
            "_rk_store.isra.0", "_rk_whole", "_sp_bounce", "_rom_tl", "_rk_put"
        )) != (0x06010BC4, 0x06010BF0, 0x002EE4F8, 0x060E3010, 0x0601091C):
            raise ValueError("Unexpected raw sector layout")
        address = TRIALS[name][0]
        pos = address - origin
        if runtime[pos:pos + 148] != bytes(148) or len(code) != 120:
            raise ValueError("No room for raw sector helpers")
        buf = bytearray(data)
        # Redirect rk_store's private rk_put target. In rk_whole, branch
        # after the packed case and reuse the old raw loop count as a pointer.
        buf[0x5EC:0x5F0] = address.to_bytes(4, "big")
        buf[0x5FC:0x602] = bytes.fromhex("d005402b0009")  # mov.l @(5,pc),r0 / jmp @r0 / nop
        buf[0x614:0x618] = (address + 0x48).to_bytes(4, "big")
        result[".sup"] = support, bytes(buf)
        result[".hw"] = origin, runtime[:pos] + code + runtime[pos + len(code):]
    elif name in ("discard", "span"):
        if tuple(symbols.get(k) for k in ("_rk", "_rk_mine", "_rk_in", "_rk_put")) != (
            0x002D4834, 0x0601067C, 0x060107A0, 0x0601091C
        ):
            raise ValueError("Unexpected eviction layout")
        stub, helper = code[:220], code[220:]
        start = TRIALS[name][0] - support
        pos = 0x06026B84 - origin
        if runtime[pos:pos + 148] != bytes(148) or len(helper) != 104:
            raise ValueError("No room for eviction helper")
        buf = bytearray(data)
        # Only the failed search and its private literal change.
        buf[start + 2:start + 62] = stub[2:62]
        buf[start + 204:start + 208] = stub[204:208]
        result[".sup"] = support, bytes(buf)
        result[".hw"] = origin, runtime[:pos] + helper + runtime[pos + len(helper):]
    elif name in ("linear", "bands"):
        # The loader reserves 0xa00 bytes. Only the last 20 are unused.
        # Preserve all instructions between the cursor logic and the helper.
        if (symbols.get("_rk_place"), symbols.get("_rk_in"), symbols.get("_pool_n")) != (
            0x060108B4, 0x060107A0, 0x060E72E8
        ):
            raise ValueError("Unexpected pool layout")
        start = TRIALS[name][0] - support
        if start + len(code) != 0xA00 or len(data) != 0xA00 - 20:
            raise ValueError("Unexpected pool search size")
        result[".sup"] = support, data[:start] + code[:24] + data[start + 24:] + code[-20:]
    elif name == "epoch":
        # Drop the assembler alignment nop. The original literal pool stays in place.
        start = 0x0603E312 - origin
        result[".hw"] = origin, runtime[:start] + code[2:] + runtime[start + 28:]
    elif name in ("cost", "guard"):
        # Reuse the duplicate keep_ctr literal for the call target. The delay
        # slot clears r3. The helper either returns to the normal placement
        # path or jumps to the counter store with RK_BAD still in r5.
        buf = bytearray(runtime)
        address = TRIALS[name][0]
        for pc, before, after in (
            (address, bytes(88), code),
            (0x0603E336, bytes.fromhex("d214"), bytes.fromhex("d213")),
            (0x0603E344, bytes.fromhex("e30022316593"), bytes.fromhex("d010400be300")),
            (0x0603E388, symbols["_keep_ctr"].to_bytes(4, "big"), address.to_bytes(4, "big")),
        ):
            start = pc - origin
            if len(before) != len(after) or buf[start:start + len(before)] != before:
                raise ValueError(f"Unexpected instruction or data at {pc:#x}")
            buf[start:start + len(after)] = after
        result[".hw"] = origin, bytes(buf)
    else:
        # Place the handler in the reserved padding. Never copy the .org fill bytes.
        buf = bytearray(block)
        buf[:24] = code[:24]
        buf[0x50E:0x512] = code[0x50E:0x512]
        result[".blk_k"] = base, bytes(buf)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, help="Root of the M16 SH-2 compiler")
    args = parser.parse_args()
    for variant in TRIALS:
        print(variant, sha256(assemble(variant, args.compiler)).hexdigest())
