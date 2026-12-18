"""0 = unknown. Low 3 bits are the hero, 8 = normal, 16 = powerful spell."""
from functools import lru_cache
from typing import NamedTuple

# Weights express play priorities, not literal damage. Both 5 and 6 give tier 2.
SPELLS = {
    9: ('Insatiable Hunger', 26), 17: ('Spawn Spiderlings', 54),
    10: ('Dragon Slave', 25), 18: ('Light Strike Array', 49),
    11: ('Magic Missile', 23), 19: ('Nether Swap', 69),
    12: ('Crystal Nova', 22), 20: ('Freezing Field', 72),
    13: ('Frost Blast', 24), 21: ('Chain Frost', 53),
    14: ('Splinter Blast', 21), 22: ('Cold Embrace', 56),
}


def reward(hero, length):
    return (hero & 7) | (16 if length>=5 else 8) if length>=4 else 0


class Move(NamedTuple):
    a: int
    b: int
    score: float
    longest: int
    waves: int
    activated: int
    creates: tuple = ()
    casts: tuple = ()
    follow: tuple = ()


@lru_cache(None)
def geometry(n):
    rows = [tuple(range(i, i+n)) for i in range(0, n*n, n)]
    cols = list(zip(*rows))
    edges = [(i,j) for line in rows+cols for i,j in zip(line,line[1:])]
    return rows, cols, edges


def matches(board, n):
    rows, cols, _ = geometry(n)
    runs = []
    for line in rows+cols:
        prev = start = 0
        for k, i in enumerate(line):
            x = board[i] & 7
            if prev != x:
                if prev and k-start >= 3:
                    runs.append(line[start:k])
                start, prev = k, x
        if prev and n-start >= 3:
            runs.append(line[start:])
    return runs


def gravity(board, cleared, n):
    for col in geometry(n)[1]:
        keep = [board[i] for i in col if i not in cleared]
        for i, x in zip(col, [0]*(n-len(keep)) + keep):
            board[i] = x


@lru_cache(None)
def supports(n):
    """All pairs of cells which could complete a line at each swap endpoint."""
    rows,cols,edges=geometry(n)
    triples=[line[i:i+3] for line in rows+cols for i in range(n-2)]
    def pairs(pos,other):
        return tuple(tuple(i for i in t if i!=pos) for t in triples
                     if pos in t and other not in t)
    return tuple((a,b,pairs(a,b),pairs(b,a)) for a,b in edges)


def _options(board, n):
    if len(board) != n*n or matches(board, n):
        return
    colors=tuple(x&7 for x in board)
    for a,b,left,right in supports(n):
        x,y=colors[a],colors[b]
        if not x or not y or x==y:
            continue
        if not (any(colors[i]==colors[j]==y for i,j in left) or
                any(colors[i]==colors[j]==x for i,j in right)):
            continue
        after = list(board)
        after[a], after[b] = after[b], after[a]
        runs = matches(after, n)
        if not runs:
            continue
        longest = max(map(len, runs))
        score = waves = 0
        casts, creates = [], []
        while runs:
            cleared = set().union(*runs)
            longest=max(longest,max(map(len,runs)))
            creates.extend(reward(after[r[0]],len(r)) for r in runs if len(r)>=4)
            casts.extend(after[i] for i in sorted(cleared) if after[i] in SPELLS)
            bonus = sum(SPELLS[x][1] for x in creates)*.76
            active = sum(SPELLS[x][1] for x in casts)
            score += (len(cleared) + bonus + active + 2*(len(runs)-1)) * 0.84**waves
            waves += 1
            # Spell effects and newly spawned pieces are unknowable at this point.
            if creates or casts:
                break
            gravity(after, cleared, n)
            runs = matches(after,n)
        score += (a//n+b//n)*0.024
        move=Move(a,b,score,longest,waves,len(casts),tuple(creates),tuple(casts))
        yield move, (None if creates or casts else tuple(after))


def candidates(board,n):
    for move,_ in _options(board,n):
        yield move


def priority(move):
    # A line we can complete now ranks ahead of speculative follow-ups.
    # Prefer activating an existing spell over an ordinary triple.
    return (move.longest, bool(move.casts),
            move.follow[2] if move.follow else 0, move.score)


@lru_cache(192)
def _plan(board,n,rejected):
    options=[(m,after) for m,after in _options(board,n) if (m.a,m.b) not in rejected]
    if not options:
        return None
    best=max((m for m,_ in options),key=priority)
    if best.longest>=4 or best.casts:
        return best
    for move,after in options:
        if after is None:
            continue
        # Leave random incoming gems blank. Never swap with them or count
        # them toward a line. Recompute the plan after the real drop.
        future=max((m for m in candidates(after,n) if m.longest>=4),
                   key=priority,default=None)
        if future:
            move=move._replace(follow=(future.a,future.b,future.longest),
                               score=move.score+.52*future.score)
            if priority(move)>priority(best):
                best=move
    return best


def choose(board,n,rejected=frozenset()):
    return _plan(tuple(board),n,frozenset(rejected))
