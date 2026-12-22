"""HOME-05 HOST prototype. No hardware, scheduler or move-table writes."""
from dataclasses import dataclass


# Saturn active-low words from saturn/rt/pad.c. A and B are proposed menu keys.
NEUTRAL = 0xffff
UP, DOWN, START, A, B = 0x1000, 0x2000, 0x0800, 0x0400, 0x0100
PAD_BITS = 0xfff8
EXIT_ACTIONS = ("Restart", "Character Select", "Main Menu")


@dataclass(frozen=True)
class Context:
    fighter: int
    variant: str
    form: str
    profile: str


@dataclass(frozen=True)
class Move:
    name: str
    command: tuple[str, ...]
    requires: str = ""


def move_list(owner, points, profiles, bindings, catalog, shared):
    """Resolve the current point fighter on each opening. Missing data fails closed.

    Tokens prefixed with @ refer to logical buttons. Remaining text is literal.
    Inputs are caller-owned snapshots, never reads from an assumed RAM offset.
    """
    if owner not in (0, 1):
        raise ValueError("expected a player index")
    context = Context(*points[owner], profiles[owner])
    assignments = bindings[owner]
    rows = []
    for move in (*catalog[context], *shared[context.profile]):
        command = tuple(assignments[t[1:]] if t.startswith("@") else t
                        for t in move.command)
        rows.append(Move(move.name, command, move.requires))
    return tuple(rows)


@dataclass(frozen=True)
class Decision:
    # None withholds gameplay delivery. Services continue on every poll.
    words: tuple[int, int] | None
    screen: str
    owner: int | None
    navigation: str | None = None
    service: bool = True


class Pause:
    """One poll per input sample. The scheduler supplies its own boundary verdict."""

    def __init__(self, *, practice=False, exits=()):
        if not set(exits).issubset(EXIT_ACTIONS):
            raise ValueError("unknown exit")
        self.items = ("Resume", "Move List", "Controls")
        if practice:
            self.items += ("Practice Settings",)
        self.items += tuple(x for x in EXIT_ACTIONS if x in exits)
        self.owner = None
        self.previous = (0, 0)
        self.last_game = (NEUTRAL, NEUTRAL)
        self.screen = "game"
        self.index = 0

    def poll(self, words, *, safe):
        if len(words) != 2 or any(not 0 <= w <= NEUTRAL for w in words):
            raise ValueError("expected two active-low 16-bit pad words")
        held = tuple(~w & PAD_BITS for w in words)
        edges = tuple(h & ~p for h, p in zip(held, self.previous))
        self.previous = held
        if self.screen == "game":
            self.owner = next((i for i, e in enumerate(edges) if e & START), None)
            if self.owner is None:
                self.last_game = tuple(words)
                return Decision(self.last_game, "game", None)
            self.screen = "pending"
        edge = edges[self.owner]
        if self.screen == "pending":
            if not safe:
                # Finish pending work without fabricating release edges.
                return Decision(self.last_game, "pending", self.owner)
            self.screen = "menu"
            self.index = 0
        elif self.screen == "release":
            if not any(held) and safe:
                self.screen = "game"
                self.owner = None
                self.last_game = (NEUTRAL, NEUTRAL)
                return Decision(self.last_game, "game", None)
        elif self.screen == "menu":
            if edge & (START | B):
                self.screen = "release"
            elif edge & (UP | DOWN):
                delta = int(bool(edge & DOWN)) - int(bool(edge & UP))
                self.index = (self.index + delta) % len(self.items)
            elif edge & A:
                item = self.items[self.index]
                if item == "Resume":
                    self.screen = "release"
                elif item in EXIT_ACTIONS:
                    self.screen = "confirm"
                else:
                    self.screen = item
        elif self.screen == "confirm":
            if edge & (B | START):
                self.screen = "menu"
            elif edge & A and safe:
                self.screen = "handoff"
                return Decision(None, self.screen, self.owner, self.items[self.index])
        elif self.screen != "handoff" and edge & (B | START):
            self.screen = "menu"
        return Decision(None, self.screen, self.owner)
