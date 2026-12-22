"""Reproduce MVC1992 controller inputs. Emit one route to a new file."""
import argparse
from hashlib import sha256
from pathlib import Path


BASE = Path(__file__).resolve().parents[2] / "routes" / "versus2p.route"
START = 3283
END = 4112


def route(player, *, without_hk=False):
    if player not in (1, 2):
        raise ValueError("expected player 1 or 2")
    data = BASE.read_bytes()
    if sha256(data.replace(b"\r\n", b"\n")).hexdigest() != (
            "7ae7a411f1c4b0387dcd2974877424ebba57b7aa478bf066c76ed14bf4df337d"):
        raise ValueError("unexpected versus2p reference")
    prefix = [line for line in data.decode("ascii").splitlines()[:-1]
              if int(line.split()[0]) < START]
    # Raw directions on this route. Keep the other side neutral.
    horizontal = 2 if player == 1 else 1
    buttons = 64 if without_hk else 64 | 512
    shift = 4 if player == 1 else 14
    prefix.append(f"{START} 0")
    for attempt in range(22):
        first = START + 8 + 29 * attempt
        for offset, pad in ((0, 4), (4, 4 | horizontal), (6, horizontal),
                            (8, 8 | horizontal | buttons), (10, buttons), (12, 0)):
            prefix.append(f"{first + offset} {pad << shift}")
    return ("\n".join(prefix) + f"\nlast {END}\n").encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("player", type=int, choices=(1, 2))
    parser.add_argument("output", type=Path)
    parser.add_argument("--without-hk", action="store_true")
    args = parser.parse_args()
    payload = route(args.player, without_hk=args.without_hk)
    with args.output.open("xb") as stream:
        stream.write(payload)
