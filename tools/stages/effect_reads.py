"""Host-only CD scheduling for independent kit decoder streams.

Use measured costs for these exact streams. Each read starts with a
descriptor, then its stream, repeated until zero padding or the end.
No stream or destination crosses a buffer boundary. The external plan
retains the number of sectors and blocks per read.
"""
import struct
import zlib


def stream(raw):
    if not 0 < len(raw) <= 4096:
        raise ValueError("block size")
    body = zlib.compress(raw, 9)[2:-4]
    return body + bytes(4 + (-len(body) % 4))


def plan(buffers, measured, limit):
    entries = []
    for buf in buffers:
        if not buf:
            raise ValueError("empty destination")
        for i in range(0, len(buf), 4096):
            whole = buf[i:i+4096]
            parts = [whole]
            if measured[stream(whole)] > limit:
                parts = [whole[j:j+2048] for j in range(0, len(whole), 2048)]
            for raw in parts:
                body = stream(raw)
                cost = measured[body]
                if not 0 < cost <= limit:
                    raise ValueError("unbudgeted stream")
                entries.append((raw, body, cost))
    return _pack(entries)


def _pack(entries):
    reads = []
    for raw, body, metric in entries:
        entry = struct.pack(">HH", len(raw), len(body)) + body
        if not reads or len(reads[-1][0]) + len(entry) > 20480:
            reads.append((bytearray(), []))
        reads[-1][0].extend(entry)
        reads[-1][1].append(metric)
    return [(bytes(payload) + bytes(-len(payload) % 2048), steps)
            for payload, steps in reads]


def verify(reads, buffers):
    pending = iter(buffers)
    target = b""
    for payload, costs in reads:
        if not costs or not 0 < len(payload) <= 20480 or len(payload) % 2048:
            raise ValueError("read extent")
        pos = 0
        for _ in costs:
            if not target:
                target = next(pending, b"")
            if pos + 4 > len(payload):
                raise ValueError("short descriptor")
            n, size = struct.unpack_from(">HH", payload, pos)
            pos += 4
            body = payload[pos:pos+size]
            if n > len(target) or len(body) != size or body != stream(target[:n]):
                raise ValueError("unexpected block")
            if zlib.decompress(body, -15) != target[:n]:
                raise ValueError("decode")
            target = target[n:]
            pos += size
        if len(payload) - pos >= 2048 or any(payload[pos:]):
            raise ValueError("read padding")
    if target or next(pending, None) is not None:
        raise ValueError("truncated plan")

def schedule(reads, durations, depth):
    """Optimistic field counts. One outstanding read, one decode per field.

    A buffer remains occupied through its last decode. Caller supplies
    complete read durations including polling. Service and CPU contention
    are outside this estimate. Return file release and decode completion.
    """
    if depth not in (1, 2):
        raise ValueError("buffer count")
    closed = 0
    releases = []
    for (_, steps), duration in zip(reads, durations, strict=True):
        if type(duration) is not int or duration <= 0 or not steps:
            raise ValueError("read duration or step count")
        available = releases[-depth] if len(releases) >= depth else 0
        closed = max(closed, available) + duration
        releases.append(max(closed, releases[-1] if releases else 0) + len(steps))
    return closed, releases[-1] if releases else 0


def staged_layout(reads, image, preload, pages):
    """Check in-place ST00 decoding before backup and index initialization.

    Stage sector-padded reads at the end of the resident run. Decode the
    image forward and the preload into a separate run. Keep descriptors
    intact until each stream has been consumed. Return byte offsets for
    the first read and minimum output-to-unread clearance.
    """
    if not image or not preload or type(pages) is not int or pages <= 0:
        raise ValueError("invalid staging input")
    verify(reads, (image, preload))
    start = pages * 4096 - sum(len(payload) for payload, _ in reads)
    if start < 0:
        raise ValueError("staging exceeds allocation")
    src = start
    dest = 0
    margin = start
    for payload, steps in reads:
        pos = 0
        for _ in steps:
            n, size = struct.unpack_from(">HH", payload, pos)
            if dest < len(image):
                margin = min(margin, src + pos - (dest + n))
                if margin < 0:
                    raise ValueError("output overlaps unread input")
            dest += n
            pos += size + 4
        src += len(payload)
    return start, margin


def staged_st00(image, preload):
    """Reproduce the exact private ST00 decoder fixture, without a disc.

    Split indices refer to consecutive 4 KiB blocks, restarting at the
    preload boundary. MVC638 measured >238500 modeled SH-2 cycles for
    these 17 blocks. This is a frozen layout, not a cost prediction for
    other builds. Regenerate the profile before changing either hash.
    """
    from hashlib import sha256
    if (len(image), len(preload)) != (360064, 57856) or sha256(
            image + preload).hexdigest() != "d93ddfa378b775c87e4969b4685a194cec8378d9e6d39100182ee8e09e806a82":
        raise ValueError("ST00 source changed")
    split = {0, 1, 2, 3, 12, 18, 26, 30, 44, 48, 52, 56, 60, 67, 71, 75, 94}
    entries = []
    index = 0
    for buf in (image, preload):
        for off in range(0, len(buf), 4096):
            block = buf[off:off+4096]
            size = 2048 if index in split else 4096
            index += 1
            for j in range(0, len(block), size):
                raw = block[j:j+size]
                body = stream(raw)
                entries.append((raw, body, len(raw)))
    reads = _pack(entries)
    payload = b"".join(p for p, _ in reads)
    if (sha256(payload).hexdigest() != "4e57ca9e1001f5df82929cc1f250c0c3910538aa013db41f1249183669a95c88"
            or staged_layout(reads, image, preload, 104) != (260096, 38160)):
        raise ValueError("ST00 compression or layout changed")
    return payload


def direct_st00(image, preload):
    """Frozen ST00 trial. Read directly into a contiguous 104-page run.

    The first 29 sectors hold 452 preload patterns. SER1 starts at the
    next sector, so both its table and 128-byte patterns remain aligned.
    The 486 native backups and their index require separate storage.
    """
    from hashlib import sha256
    if (len(image), len(preload)) != (360064, 57856):
        raise ValueError("ST00 extent changed")
    payload = preload.ljust(29*2048, b"\0") + image.ljust(176*2048, b"\0")
    if sha256(payload).hexdigest() != "6a2b58b1ae3a319ce42e895e66cfcd962ca0d33ba2e7faed0c8497b0860d3785":
        raise ValueError("ST00 direct payload changed")
    return payload
