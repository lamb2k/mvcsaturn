"""Build a pad-only partner-call variant without changing pinned route producers.

The standard bot's distance check schedules four samples of button 5.
ROUTES.md verifies the partner chord as 2+5. Limit this substitution to
that one decision. The historical bot, prerecorded pairs, tag, and tuned
boss policy keep their original inputs. The ordinary fallback also runs
during boss fights. Only use the generated copy in a separate test job.
"""
import argparse
from pathlib import Path


OLD = '''  if frame - p.lastassist > 150 and dist > 0x40 and r < 0.2 then      -- call the partner assist (Button 5)
    p.lastassist = frame; q(p, "", {5}, 4); q(p, "", {}, 10); return
  end'''
NEW = OLD.replace("(Button 5)", "(Buttons 2+5)").replace("{5}, 4", "{2, 5}, 4")


def variant(source):
    if source.count(OLD) != 1 or NEW in source:
        raise ValueError("expected one legacy partner branch")
    return source.replace(OLD, NEW)


def generate(path):
    text = variant(Path(__file__).with_name("bot.lua").read_text(encoding="utf-8"))
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    generate(parser.parse_args().output)
