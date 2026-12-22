"""Streaming analysis of signed 16-bit little-endian stereo at 44100 Hz.

Run with python -B pcm_extent.py audio.wav timed.tsv pins1034.tsv FIRST LAST [--fields].
The command consumes a WAV and the matching field/active/pcm_frames
clock table. Each active row after the first closes one PCM interval.
Optional --fields prints field JSON records before the final summary.
Use Extent.add(field, start_pair, pcm_bytes) for a field-at-a-time API.
Indices are absolute zero-based stereo pairs, stops exclusive.
Only exactly zero samples are counted. No source or perceptual verdict.
"""
import argparse
import json
import shutil
import struct
import sys
import tempfile
import wave
from dataclasses import dataclass
from typing import Optional

RATE = 44100
PAIR = struct.Struct('<hh')

def require(ok, message):
    if not ok:
        raise ValueError(message)

@dataclass
class Run:
    zeros: int = 0
    tail: int = 0
    leading: int = 0
    longest: int = 0
    peak_start: Optional[int] = None
    peak_field: Optional[int] = None
    peak_last: Optional[int] = None
    tail_field: Optional[int] = None
    at_start: bool = True

    def cut(self):
        self.tail = 0
        self.tail_field = None
        self.at_start = False

    def push(self, zero, index, field):
        if not zero:
            self.cut()
            return
        self.zeros += 1
        self.leading += self.at_start
        if not self.tail:
            self.tail_field = field
        self.tail += 1
        if self.tail > self.longest:
            self.longest = self.tail
            self.peak_start = index + 1 - self.tail
            self.peak_field = self.tail_field
            self.peak_last = field

    def result(self):
        return dict(zeros=self.zeros, leading=self.leading, trailing=self.tail,
                    longest=self.longest, longest_ms=self.longest*1000/RATE,
                    start=self.peak_start,
                    stop=None if not self.longest else self.peak_start+self.longest,
                    first_field=self.peak_field, last_field=self.peak_last)

class Stats:
    def __init__(self):
        self.count = 0
        self.runs = [Run() for _ in range(3)]
        self.low = [32768,32768]
        self.high = [-32769,-32769]

    def cut(self):
        for run in self.runs:
            run.cut()

    def push(self, left, right, index, field):
        self.count += 1
        self.runs[0].push(left == right == 0, index, field)
        self.runs[1].push(left == 0, index, field)
        self.runs[2].push(right == 0, index, field)
        for ch, value in enumerate((left,right)):
            if value < self.low[ch]:
                self.low[ch] = value
            if value > self.high[ch]:
                self.high[ch] = value

    def result(self):
        out = dict(pairs=self.count, stereo=self.runs[0].result())
        for ch, side in enumerate(('left','right')):
            low, high = self.low[ch], self.high[ch]
            out[side] = dict(self.runs[ch+1].result(),
                             minimum=low if self.count else None,
                             maximum=high if self.count else None,
                             all_zero=low == high == 0 if self.count else None,
                             constant=low == high if self.count else None)
        return out

class Extent:
    """Consume one field per call. Missing fields, missing pairs and empty
    buffers break runs. Regressing fields or overlapping buffers are invalid.
    Keep a fixed amount of state. On ties retain the first longest run.
    """
    def __init__(self):
        self.total = Stats()
        self.first = self.last = self.start = self.stop = None
        self.fields = self.empty = self.missing_fields = self.missing_pairs = 0
        self.zero_fields = self.atypical = 0

    def add(self, field, start_pair, pcm):
        require(type(field) is int and field >= 0 and type(start_pair) is int
                and start_pair >= 0, 'negative or noninteger field/clock')
        require(isinstance(pcm,(bytes,bytearray,memoryview)), 'PCM bytes required')
        raw = memoryview(pcm)
        require(raw.c_contiguous and raw.itemsize == 1 and raw.nbytes % 4 == 0,
                'need contiguous complete s16le stereo pairs')
        count = raw.nbytes//4
        skipped = gap = 0
        if self.first is None:
            self.first, self.start = field, start_pair
        else:
            skipped = field-self.last-1
            gap = start_pair-self.stop
            require(skipped >= 0 and gap >= 0, 'repeated field or clock overlap')
        if skipped or gap or not count:
            self.total.cut()
        self.missing_fields += skipped
        self.missing_pairs += gap
        self.last = field
        self.stop = start_pair+count
        self.fields += 1
        self.empty += count == 0
        self.atypical += count not in (0,737,738)
        local = Stats()
        for index, (left,right) in enumerate(PAIR.iter_unpack(raw),start_pair):
            local.push(left,right,index,field)
            self.total.push(left,right,index,field)
        self.zero_fields += bool(count and local.runs[0].zeros == count)
        return dict(field=field, start_pair=start_pair, stop_pair=self.stop,
                    missing_fields_before=skipped, missing_pairs_before=gap,
                    empty=not count, **local.result())

    def result(self):
        return dict(rate=RATE, first_field=self.first, last_field=self.last,
                    fields=self.fields, start_pair=self.start, stop_pair=self.stop,
                    missing_fields=self.missing_fields, missing_pairs=self.missing_pairs,
                    empty_fields=self.empty, whole_zero_fields=self.zero_fields,
                    atypical_nonempty_fields=self.atypical, **self.total.result())

def checked(source, table, pins, first, last, emit=None):
    """Require canonical Ymir WAV bytes and agreement of two views of one PCM count."""
    header = source.read(44)
    size = source.seek(0, 2) - 44
    require(0 <= size <= 0xffffffff-36 and size % 4 == 0, 'invalid PCM size')
    require(header == struct.pack('<4sI8sIHHIIHH4sI', b'RIFF', size+36,
            b'WAVEfmt ', 16, 1, 2, RATE, RATE*4, 4, 16, b'data', size),
            'invalid Ymir WAV header')
    require(0 < first < last, 'invalid field bounds')
    def verified():
        yield next(table, '')
        for line, pin in zip(table, pins, strict=True):
            words = pin.split()
            require(len(words) == 6, 'bad pins1034 row')
            yield line, int(words[0]), int(words[-1])
    source.seek(0)
    with wave.open(source, 'rb') as wav:
        return timed(wav, verified(), emit, bounds=(first, last))


def timed(wav, table, emit=None, *, bounds=None):
    """Read complete WAV and active tail of an ordinary timed.tsv.
    Verify clock structure, not capture lineage. No undeclared gap is joined.
    """
    require(wav.getparams()[:3] == (2,2,RATE) and wav.getcomptype() == 'NONE',
            'need 44100 Hz 16-bit uncompressed stereo')
    names = next(table,'').split()
    require(len(names) == len(set(names)) and
            {'field','active','pcm_frames'} <= set(names), 'bad clock header')
    cols = [names.index(k) for k in ('field','active','pcm_frames')]
    stats = Extent()
    first = prior_field = prior_clock = None
    for line in table:
        if bounds:
            line, pin_field, pin_clock = line
        row = line.split()
        require(len(row) == len(names), 'incomplete clock row')
        field, active, stop = (int(row[i]) for i in cols)
        if bounds:
            require((field, stop) == (pin_field, pin_clock), 'pin mismatch')
            require(active == (bounds[0] if field >= bounds[0] else 0)
                    and field <= bounds[1], 'unexpected active window')
        require(min(field,active,stop) >= 0 and stop <= wav.getnframes(), 'bad clock')
        if prior_field is not None:
            require(field == prior_field + 1 and stop >= prior_clock, 'clock discontinuity')
        if first is None:
            if not active:
                prior_field, prior_clock = field, stop
                continue
            require(field == active, 'missing active baseline')
            first = field
            wav.setpos(stop)
        else:
            require(active == first, 'active field gap')
            count = stop-prior_clock
            require(0 <= count <= RATE, 'bad field duration')
            raw = wav.readframes(count)
            require(len(raw) == 4*count, 'short WAV payload')
            report = stats.add(field,prior_clock,raw)
            if emit:
                emit(report)
        prior_field, prior_clock = field,stop
    require(stats.fields and stats.stop == wav.getnframes(), 'missing active window or WAV tail')
    if bounds:
        require(prior_field == bounds[1], 'missing final field')
    return stats.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio")
    parser.add_argument("clock")
    parser.add_argument("pins")
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    parser.add_argument("--fields", action="store_true")
    args = parser.parse_args()

    def show(item):
        print(json.dumps(item, sort_keys=True))

    with open(args.audio, "rb") as src, open(args.clock) as table, open(args.pins) as pins:
        with tempfile.SpooledTemporaryFile(max_size=2**20, mode="w+t") as pending:
            def stage(item):
                pending.write(json.dumps(item, sort_keys=True) + "\n")

            summary = checked(src, table, pins, args.first, args.last,
                              stage if args.fields else None)
            pending.seek(0)
            shutil.copyfileobj(pending, sys.stdout)
            show(summary)
