"""Summarize power-on Ymir ladder telemetry. No visual or hardware verdict."""
import argparse
import json
from pathlib import Path
import struct

HEADER = "field gf mode won stage hp1 hp2 body missing pad".split()


def check_campaign_edge(mode, new, awarded, field):
    """Validate a pre-ending mode change on the continuous winning route."""
    expected = {0: 4, 4: 8, 8: 12, 12: 4 if awarded else 16, 16: 4}
    if new != expected.get(mode):
        raise ValueError(f"interrupted campaign at {field}: {mode} to {new}")


def check(rows, exit_code=None, *, continuous=False):
    wins, starts, continues = [], [], []
    last, mode, target, end = 0, None, 0, []
    previous_won = None
    awarded = False
    for row in rows:
        f, gf, new, won, st, _, _, _, misses, pad = row
        if f <= last or not (0 <= gf <= 65535 and 0 <= pad <= 65535):
            raise ValueError(f"invalid event at {f}")
        if mode is None and (new != 0 or won):
            raise ValueError("missing opening or seeded start")
        if (continuous or exit_code == 0) and mode is not None and new != mode and len(wins) < 8:
            check_campaign_edge(mode, new, awarded, f)
        # The golden stays in fight mode after the award until ending entry.
        # A return via a reset or another match cannot establish this route.
        if len(wins) == 8:
            if new != mode and new != {8: 28, 28: 20, 20: 24}.get(mode):
                raise ValueError(f"interrupted ending after award at {f}")
            if new != 24 and won != 8:
                raise ValueError(f"lost eighth win before title at {f}")
            if mode == 24 and previous_won == 0 and won != 0:
                raise ValueError(f"win count restored after title reset at {f}")
        previous_won = won
        last = f
        if new != mode:
            if new == 8:
                if mode != 4 or won != len(wins):
                    raise ValueError(f"unexpected match entry at {f}")
                starts.append(f)
                target = 0
                awarded = False
            if new == 16:
                continues.append(f)
            if new in (28, 20, 24):
                if new != (28, 20, 24)[len(end)] or len(wins) != 8:
                    raise ValueError(f"early exit or missing ending at {f}")
                end.append(new)
            mode = new
        if won != len(wins) and not (end and won == 0):
            if new != 8 or awarded or won != len(wins) + 1 or won > 8:
                raise ValueError(f"invalid win count at {f}")
            if won == 8 and st != 9:
                raise ValueError(f"last win outside boss stage at {f}")
            wins.append(f)
            awarded = True
        if new == 8 and st == 9 and won == 7 and not awarded:
            target = f
    if not last:
        raise ValueError("no complete events")
    if exit_code == 0 and (end != [28, 20, 24] or not target):
        raise ValueError("success without full route")
    return dict(field=last, mode=mode, starts=len(starts), continues=len(continues),
                wins=len(wins), win_fields=wins, ending_modes=end, misses=misses,
                exit=exit_code, sequence_only=exit_code == 0)


def report(folder):
    exit_file = folder.parent / (folder.name + ".exit")
    code = int(exit_file.read_text()) if exit_file.exists() else None
    progress = (folder / "progress.tsv").read_bytes()
    data = (folder / "pads.bin").read_bytes()
    if code is not None and (len(data) % 12 or not progress.endswith(b"\n")):
        raise ValueError("truncated capture")
    header, *lines = progress.rsplit(b"\n", 1)[0].decode().splitlines()
    if header.split() != HEADER:
        raise ValueError("unexpected progress columns")
    rows = [list(map(int, line.split())) for line in lines]
    result = check(rows, code)
    pending = {row[0]: (row[1], row[-1]) for row in rows}
    last = 0
    for f, gf, pad in struct.iter_unpack("<III", data[:len(data)//12*12]):
        if f <= last or (f in pending and pending.pop(f) != (gf, pad)):
            raise ValueError(f"pad mismatch at {f}")
        last = f
    # The input stream buffers writes separately from flushed progress events.
    if pending and (code is not None or min(pending) <= last):
        raise ValueError("missing pad events")
    result.update(pad_field=last, pending=len(pending))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(report(parser.parse_args().folder)))
