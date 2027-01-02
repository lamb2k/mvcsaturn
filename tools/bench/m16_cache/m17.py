"""M17 development comparison on matched Trial 4 slow-drive recordings."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys

from compare import GAME, require, step_records
from drive_overlap import directory
from match_prediction import expanded
from match_stalls import scope
import program_residency
from roster_plan import OPENING, identity, select
import sound_deadlines
from stage_transfer import report as stage_report
import tile_lifetime


def matched(before, after):
    a, b = before("ram0.bin"), after("ram0.bin")
    require(a == b and select(b) == OPENING, "Unexpected opening or unsupported profile")
    left, right = [step_records(read("step.tsv"), 4000)[1] for read in (before, after)]
    require(all(x[k] == y[k] for x, y in zip(left, right, strict=True) for k in GAME),
            "Gameplay diverged")
    return identity(b)


def compare(image, pairs, pack):
    """Compare the pinned stage plan with passive input at each origin."""
    require(sorted(row[0] for row in pairs) == [39600, 65000], "Need both matched inputs")
    table = sound_deadlines.from_image(image)
    routes, inputs = {}, {}
    with image.open("rb") as stream:
        files = directory(stream)

        @lru_cache(None)
        def get(name):
            (a, b), = [(a, b) for a, b, f in files if f == name]
            stream.seek((a-150)*2048)
            data = stream.read((b-a)*2048)
            require(len(data) == (b-a)*2048, "Truncated disc file")
            return data

        for origin, baseline, trial, drive in pairs:
            before, after = [scope(read, origin)[0] for read in (baseline, trial)]
            key = matched(before, after)
            delivery = stage_report(after, drive, layout="stage_pin")
            sound = [sound_deadlines.analyze(read, table) for read in (before, after)]
            routes[origin] = dict(match=key, layout=select(after("ram0.bin")).layout,
                                  delivered=delivery["returned"],
                                  playback=sound_deadlines.pair(*sound),
                                  music=[(s["music_start"], s["underruns"]) for s in sound],
                                  starts=[len(s["starts"]) for s in sound],
                                  proposed=sound[1]["proposals"],
                                  tile_model=tile_lifetime.report(after, get))
            inputs[origin] = after, drive
        programs = program_residency.report(get("OVL.BIN"), get("CART.BIN"), get("ROMD.BIN"),
                                            files, inputs, pack=pack)
    return dict(development="M17", routes=routes, program_model=programs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    for origin in (39600, 65000):
        parser.add_argument("--input-" + str(origin), required=True, type=Path, nargs=3,
                            metavar=("CONTROL", "TRIAL", "TRIAL_DRIVE"))
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/data"))
    from romd_blk import pack
    pairs = []
    for origin in (39600, 65000):
        control, candidate, log = getattr(args, "input_" + str(origin))
        pairs.append((origin, expanded(control), expanded(candidate),
                      log.read_text(encoding="ascii").splitlines()))
    print(json.dumps(compare(args.image, pairs, pack), indent=2))
