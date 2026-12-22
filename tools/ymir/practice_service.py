"""MVC2299 service99.tsv, forced second restart on private 1307c7dd."""
from hashlib import sha256


# Verified against the linked instructions, including the final untaken
# loop branch. The digest covers PC, opcode and delay state in order.
LEAF = "85e6b25909c3e74bb184705b8e871ef0257f06576448842de052a7bfdf0e0b40"


def check_handoffs(first, second):
    """Require both measured pending windows. A drained trace needs review."""
    for attempt, rows, start, head, field in (
            (1, first, 43, 4129, 6227), (2, second, 102, 4664, 6802)):
        labels = ("stage", "choose", "handoff") if attempt == 1 else (
            "stage", "choose", "call", "ret", "call", "ret", "post", "handoff")
        if len(rows) != len(labels):
            raise ValueError("incomplete handoff")
        for i, (r, label) in enumerate(zip(rows, labels)):
            pending = 2 if attempt == 1 or label == "handoff" else 1
            expected_field = field + int(attempt == 2 and label == "handoff")
            if (len(r) != 103 or r[:5] != (label, start+i, expected_field, 3 if i < 2 else 4, attempt)
                    or r[18:20] != (pending, head) or r[24:26] != (0, 0)
                    or r[64] or (label == "handoff" and r[5] != 0x279b894)):
                raise ValueError("changed handoff or dequeue")


def service_window(lines, arm):
    """Check the recorded stage and local copy. Never authorize a restart."""
    if arm not in (4, 5, 6, 7):
        raise ValueError("unknown selection arm")
    events = [None]
    ops = []
    for line in lines:
        parts = line.split()
        if not parts:
            raise ValueError("blank service row")
        row = (parts[0], *map(int, parts[1:]))
        if row[0] == "op":
            if (len(row) != 5 or len(events) == 1 or row[1] != len(events)-1
                    or events[-1][0] != "call"):
                raise ValueError("detached instruction")
            if row[1] == 106:
                ops.append(" ".join(parts))
        else:
            if len(row) != 103 or row[1] != len(events):
                raise ValueError("broken service sequence")
            events.append(row)
    if len(ops) != 44 or sha256("\n".join(ops).encode()).hexdigest() != LEAF:
        raise ValueError("changed roster copy path")
    stages = [(r[1], r[2], r[17], r[5], r[64]) for r in events[1:]
              if r[0] == "stage" and r[4] == 2]
    if stages != [(57, 6775, 0x279b894, 0x60318be, 3),
                  (102, 6802, 0x279dcf8, 0x279dcfa, 0)]:
        raise ValueError("missing or changed stage clear")
    window = events[102:110]
    check_handoffs(events[43:46], window)
    call, ret, post, handoff = window[4:]
    raw = 0x12180e04 if arm % 2 else 0x1214140e
    saved = 0x1218140e
    owner_mask = 2-arm % 2
    for r in window:
        if r[35:38] != (0, 0, saved) or r[102] != owner_mask << 8:
            raise ValueError("changed owner or recording")
    if (call[5:9] != (0x6016b84, 0x2f86, 0, 0x6017fb8)
            or call[11:13] != (4, owner_mask) or call[13] != call[9]+92
            or call[14] != raw or call[52] != 8
            or call[78:82] != tuple(raw.to_bytes(4, "big"))
            or ret[5] != call[8] or ret[9:11] != (call[9], 4)
            or post[5] != 0x249af64 or handoff[5] != 0x279b894):
        raise ValueError("unexpected call or handoff")
    for r in (ret, post):
        if (r[13:15] != (call[13]-4, saved if arm >= 6 else raw)
                or r[15:17] != call[15:17] or r[18:27] != call[18:27]
                or r[40:44] != call[40:44] or r[56:] != call[56:]):
            raise ValueError("changed delivery, input or game words")
    return raw, post[14], call[18], handoff[18]
