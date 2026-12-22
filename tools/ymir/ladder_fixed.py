"""Build and audit fixed-field P1 replay for the headless ladder diagnostics.

Pass closed, independently audited (field, raw counter, buttons) streams.
The bot still records requests in pads.bin. Use held1653.tsv for the
applied trace so ladder_replay rejects it as a natural control.
"""
from ladder_controls import check_applied
from pad_delivery import ladder_reports


def transitions(pads):
    """Compress a complete P1 recording, keeping its first field as an anchor.

    RunFrame uses the word for its current field before the field increments.
    Never quantize a transition to the next game counter or trial bot poll.
    Only a neutral tail may be extended past the end of the recording.
    """
    edges = []
    last = 0
    previous = None
    for field, counter, buttons in pads:
        if (not last < field <= 0xffffffff or not 0 <= counter <= 65535
                or counter == previous or not 0 <= buttons <= 65535
                or buttons & 15 != 8):
            raise ValueError("invalid ladder pad record")
        if not edges or edges[-1][1] != buttons:
            edges.append((field, buttons))
        last, previous = field, counter
    if not edges or edges[-1][1] != 0xfff8:
        raise ValueError("missing neutral tail")
    return edges


def verify(reference, requests, applied, reports, *, stop, first_report, stop_report):
    """Check [first sample, stop) and both ports in the instrumented subwindow.

    The trace contains field, P1 before replacement, P1 after replacement.
    The runner keeps the applied level until the bot next writes. This checks
    controller output only. Interrupt delivery and fighter reads are separate.
    """
    edges = transitions(reference)
    start = edges[0][0]
    if (not requests or requests[0][0] != start or reference[-1][0] >= stop
            or requests[-1][0] > stop or not start <= first_report < stop_report <= stop):
        raise ValueError("inconsistent replay bounds")
    result = check_applied(reference, requests, applied, start, stop)
    ports = ladder_reports(reports, reference, first=first_report, stop=stop_report)
    return dict(result, edges=len(edges), pairs=len(ports) // 2)
