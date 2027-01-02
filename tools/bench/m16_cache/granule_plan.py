"""Plan a fixed-size stage data table from an earlier set of game data keys.

Each key covers 64 bytes. This module deals in key numbers only.
A key is redundant only if its entire adjacent run is already present in
one earlier table and that table is still the last writer of every key.
"""
from collections import Counter


def check_table(keys):
    if not keys or any(type(k) is not int or not 0 <= k < 65536 for k in keys):
        raise ValueError("Missing or invalid key")
    if list(keys) != sorted(set(keys)):
        raise ValueError("Expected strictly increasing keys")


def runs(keys):
    group = []
    for key in keys:
        if group and key != group[-1] + 1:
            yield tuple(group)
            group = []
        group.append(key)
    if group:
        yield tuple(group)


def inventory(earlier, stage):
    check_table(stage)
    owners = {}
    for i, table in enumerate(earlier):
        check_table(table)
        owners.update(dict.fromkeys(table, i))
    redundant = [group for group in runs(stage)
                 if group[0] in owners and all(owners.get(k) == owners[group[0]] for k in group)]
    return owners, redundant


def plan(earlier, stage, requests, page_limit):
    """Rank exact requested ranges by summed wait plus one per request.

    A request is (byte address, length, wait in refreshes). Retain whole runs
    when possible. Charge every new page to the given table budget.
    """
    owners, redundant = inventory(earlier, stage)
    original = set(stage) | set(owners)
    pages = {k // 64 for k in original}
    if len(pages) > page_limit:
        raise ValueError("Existing tables exceed the page limit")
    removable = {0: ()}
    for group in redundant:
        for used, old in list(removable.items()):
            removable.setdefault(used + len(group), old + group)
    capacity = max(removable)
    scores = Counter()
    for address, length, wait in requests:
        if not (0 <= address < address + length <= 4194304 and length <= 64 and wait >= 0):
            raise ValueError("Invalid request")
        required = tuple(range(address // 64, (address + length - 1) // 64 + 1))
        # Never split a request between an earlier table and this table.
        if original.isdisjoint(required):
            scores[required] += wait + 1
    added = set()
    for group in sorted(scores, key=lambda g: (-scores[g], g)):
        new_pages = {k // 64 for k in group} - pages
        if len(added.union(group)) > capacity or len(pages) + len(new_pages) > page_limit:
            continue
        added.update(group)
        pages.update(new_pages)
    if len(added) not in removable:
        raise ValueError("No exact whole-run replacement at this size")
    retired = set(removable[len(added)])
    result = sorted((set(stage) - retired) | added)
    check_table(result)
    if len(result) != len(stage) or not original.issubset(set(owners) | set(result)):
        raise ValueError("Changed table length or lost a key")
    return result
