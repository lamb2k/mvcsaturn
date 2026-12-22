"""Host audit of one recorded opponent and Play Once on the same guest trace.

Validates the delivery boundary, not restart clocks or fighter behavior.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from practice_delivery import deliveries, menu_releases, retained_take, stop_drain


def segment(events, indices, route, count, slot=None):
    """Include one normal delivery after the last routed interrupt."""
    if len(indices) != count or not indices or route not in (1, 2, 3, 4):
        raise ValueError("unexpected number of routed interrupts")
    if (route > 2) != (slot is not None):
        raise ValueError("wrong segment")
    first = indices[0]
    end = next((i for i in range(indices[-1]+1, len(events))
                if events[i]['kind'] == 'irq'), None)
    if end is None or events[end]['route']:
        raise ValueError("missing first live interrupt")
    last = next((i for i in range(end, len(events)) if events[i]['kind'] == 'begin'), None)
    if last is None:
        raise ValueError("truncated live input")
    part = events[first:last+1]
    samples = deliveries(part, takeover=True, playback=slot)
    if len(samples) != count+1:
        raise ValueError("interrupted segment")
    for event in part:
        if event['kind'] == 'irq':
            ordinal = (event['head'] - part[0]['head']) & 0xffffffff
            if event['route'] != (route if ordinal < count else 0):
                raise ValueError("unexpected interrupt owner")
        if event['kind'] == 'fill':
            continue
        expected = count
        if slot is None and ordinal < count:
            expected = ordinal + int(event['kind'] not in ('irq', 'pad'))
        if event['count'] != expected:
            raise ValueError("slot count disagrees with delivery")
    return samples[:-1], samples[-1]


def check_seal(trace, count, live_field):
    """Check the one-take capture after menu_releases has identified Stop.

    The first stopped confirmation seals serial 1. The low half of
    clip_state changes during return and playback, unlike the saved length.
    This is field evidence only, not the order of delivery within a field.
    """
    sealed = left_fight = False
    epoch = None
    for row in trace:
        route = row['clip_route']
        if row['screen'] == 7 and route == 0:
            sealed = True
        serial = row.get('clip_serial')
        if type(serial) is not int or serial != int(sealed):
            raise ValueError("wrong clip serial")
        if sealed:
            state = row.get('clip_state')
            size = row.get('clip_size')
            if (type(state) is not int or state >> 16 != count
                    or type(size) is not int or size != count):
                raise ValueError("sealed clip length changed")
        # On these one-take captures the epoch changes at initialization,
        # after return to mode 8, before the Play Once confirmation.
        if epoch is None:
            if route not in (1, 2):
                continue
            epoch = 1
        current = row.get('clip_epoch')
        if type(current) is not int or current not in (1, 2) or current < epoch:
            raise ValueError("invalid clip epoch progression")
        if current != epoch:
            if not left_fight or row['mode'] != 8 or route:
                raise ValueError("wrong clip epoch boundary")
            epoch = current
        if ((route in (1, 2) and epoch != 1) or (route in (3, 4) and epoch != 2)):
            raise ValueError("wrong recording or playback epoch")
        if sealed and row['mode'] != 8:
            left_fight = True
    if not sealed or epoch != 2 or trace[-1]['field'] < live_field:
        raise ValueError("incomplete sealed clip window")


def audit(events, trace, slots, owner, *, opening=False):
    if opening is not False and opening is not None and opening not in ("pair", "stage3"):
        raise ValueError("unknown opening check")
    if owner not in (0, 1):
        raise ValueError("invalid owner")
    stopped, restored, finished = slots
    count = int.from_bytes(stopped[2:4], "big")
    if not 1 <= count <= 511:
        raise ValueError("invalid length")
    routes = (owner+1, owner+3)
    if any(e['route'] not in (0, *routes) for e in events if e['kind'] != 'fill'):
        raise ValueError("unexpected side")
    groups = [[i for i, e in enumerate(events) if e['kind'] == 'irq' and e['route'] == route]
              for route in routes]
    take, _ = segment(events, groups[0], routes[0], count)
    play, live = segment(events, groups[1], routes[1], count, finished)
    retained_take(take, play, stopped, restored, finished, owner)
    menu_releases(trace, events, owner, stopped)
    drained = stop_drain(trace, events, owner, count)
    check_seal(trace, count, live.decoded_field)
    result = dict(requester=owner+1, recorded=2-owner, count=count,
                drained=drained, final_take=take[-1].counter,
                final_play=play[-1].counter, first_live=live.counter,
                live_requester_inputs=sum(bool(s.held[owner]) for s in play))
    if opening:
        from practice_opening import compare, STAGE3_REFERENCE
        result["opening"] = compare(trace, take[0].delivery_field,
                                    play[0].delivery_field, owner+1,
                                    expected=STAGE3_REFERENCE if opening == "stage3" else None)
    return result


OBSERVERS = {
    'entry2223': ('alt', '68ef231f7aa4e21f51cd8d5219427f34906bff7dbda4cd090e7afc2984d25535',
                  '2c1a93bb307160f28e417489f5e1349a4b71cae0a7d2d640a2d50a3a857dfc29'),
    'entry2230': ('edge', '340e2b0aec35399fbe7a2d987f6e828f659931d4021a9753527098992e5a8627',
                  'f3d3e225baf21f57e6da7a69fd8f861ab4fff26b46d24f1e138a3e0a7a052b57'),
    'entry2231': ('align', '66af1366b1886eebdab15eb0a27ff359a211f9d997b3a2b4b4a550c17824da7e',
                  'a396680e56ba81c8384e4787388a3b8eb4ad4ac5a4eb69c032ba5711855791c7'),
}


def capture_context(meta, owner, files, read):
    """Separate the archived slot override from input scheduling experiments."""
    name = meta['event']
    if meta.get('arm') != 'pause' or meta.get('shadow') is not False:
        raise ValueError("unexpected capture mode")
    fixed = {'entry2166': 1, 'entry2173': 1, 'entry2175': 1, 'entry2204': 1,
             'entry2209': 2, 'entry2210': 2, 'entry2212': 2}
    player = meta.get('player', fixed.get(name))
    if type(player) is not int or player != owner+1 or player != fixed.get(name, player):
        raise ValueError("wrong capture requester")
    flags = {'alt', 'align', 'edge'}.intersection(meta)
    pins = meta.get('pins', {})
    for event, (_, _, binary) in OBSERVERS.items():
        if pins.get('ymir-s1.exe') == binary and name != event:
            raise ValueError("observer identity mismatch")
    if ('decision.tsv' in files) != (name == 'entry2223'):
        raise ValueError("unexpected decision file inventory")
    if name not in OBSERVERS:
        if flags or name not in (*fixed, 'entry2214', 'entry2216', 'entry2220'):
            raise ValueError("unsupported observer")
        return dict(observer=name, intervention=False)
    flag, script, exe = OBSERVERS[name]
    if pins.get(name+'.py') != script or pins.get('ymir-s1.exe') != exe:
        raise ValueError("observer pin mismatch")
    if flags != {flag} or type(meta[flag]) is not bool:
        raise ValueError("wrong observer flags")
    if name == 'entry2223':
        # Exact archived decision, including the field and requester-specific slots.
        expected = [16397, 55463, 21, 3, 2] if player == 1 else [16354, 43411, 21, 0, 1]
        lines = read('decision.tsv').splitlines()
        if len(lines) != 1 or list(map(int, lines[0].split())) != expected+[int(meta['alt'])]:
            raise ValueError("slot decision disagrees with capture")
    return dict(observer=name, intervention=meta.get('alt', False), **{flag: meta[flag]})


def verify_job(parent, child, folder, context, owner):
    """Match each four-arm experiment to the independent batch receipt."""
    flag = OBSERVERS[context['observer']][0]
    key = ('a' if context[flag] else 'c') + str(owner+1)
    if [r['event'] for r in parent] != ['start', 'parts', 'complete']:
        raise ValueError("incomplete experiment")
    jobs = parent[1]['jobs']
    if (set(jobs) != {'a1', 'a2', 'c1', 'c2'}
            or len({job['folder'] for job in jobs.values()}) != 4
            or jobs[key]['folder'] != folder.name
            or child['parent'] != folder.parent.name
            or child['pid'] != parent[0]['pid']
            or child['peak'] != jobs[key]['peak']):
        raise ValueError("experiment arm mismatch")


def report(folder, owner, *, opening=False, diagnostic=False):
    folder = folder.resolve()
    records = list(map(json.loads, (folder.parent/'manifest.jsonl').read_bytes().splitlines()))
    if (len(records) != 5 or [r['event'] for r in records] !=
            ['start', records[1]['event'], 'exit', 'files', 'complete']
            or records[2].get('code') != 0 or records[2].get('error')):
        raise ValueError("unfinished or failed capture")
    files, = [r['files'] for r in records if r['event'] == 'files']

    def read(name):
        raw = (folder/name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != files[name]:
            raise ValueError("capture changed: " + name)
        return raw

    def table(name):
        rows = csv.DictReader(io.StringIO(read(name).decode()), delimiter='\t')
        return [{k: v if k in ('kind', 'still') else int(v) for k, v in row.items()} for row in rows]

    if (folder/'decision.tsv').exists() != ('decision.tsv' in files):
        raise ValueError("decision file inventory mismatch")
    context = capture_context(records[1], owner, files, read)
    if context['observer'] in OBSERVERS:
        parent = (folder.parent.parent/'manifest.jsonl').read_bytes()
        verify_job(list(map(json.loads, parent.splitlines())), records[0],
                   folder.parent, context, owner)
    if context['intervention'] and diagnostic is not True:
        raise ValueError("slot intervention requires diagnostic review")
    slots = [read(name+'.bin') for name in ('stopped', 'restored', 'clip')]
    result = audit(table('entries.tsv'), table('trace.tsv'), slots, owner, opening=opening)
    return dict(result, capture=context)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--opening', choices=('pair', 'stage3'),
                        help='compare starts, optionally requiring the 8db0f261 Stage 3 setup')
    parser.add_argument('--requester', type=int, choices=(1, 2), required=True)
    parser.add_argument('--diagnostic', action='store_true',
                        help='include verified slot interventions for diagnostic comparison only')
    args = parser.parse_args()
    print(json.dumps(report(args.folder, args.requester-1, opening=args.opening,
                            diagnostic=args.diagnostic)))
