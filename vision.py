"""Small color descriptors for the 8x8 board. Coordinates relative to the client."""
from functools import lru_cache
from math import dist, sqrt
from typing import NamedTuple
from palette import MODELS
from spells import ICONS
from math import sumprod

N = 8
LABELS = '?123456'
COLORS = ('#35445e','#982c3c','#ff7238','#e15af7','#ffcf69','#586fff','#41dcce')


class Region(NamedTuple):
    x: int
    y: int
    step: float

    @property
    def size(self):
        return round(self.step*8)

    def center(self, i):
        return (round(self.x+(i%8+.5)*self.step),
                round(self.y+(i//8+.5)*self.step))


def layout(x,y,w,h):
    scale = min(w/2560,h/1440)
    return Region(round(x+w/2-982*scale),round(y+h/2-544*scale),120*scale)


# Four samples per block. The outer facets separate heroes even when the
# central portrait changes. Coarse averages resist scaling / subpixel jitter.
RING = ((-2,-3),(0,-3),(2,-3),(-3,-2),(3,-2),(-3,0),(3,0),
        (-3,2),(3,2),(-2,3),(0,3),(2,3))
CORE = ((-1,-1),(1,-1),(0,0),(-1,1),(1,1))


@lru_cache(4)
def offsets(size):
    step = size / 8
    return tuple(tuple(tuple(
        4*(round((i//8+.5+(dy+sy)*.10)*step)*size +
           round((i%8+.5+(dx+sx)*.10)*step))
        for sy in (-.35,.35) for sx in (-.35,.35))
        for dx,dy in RING+CORE) for i in range(64))


def describe(raw, blocks):
    feats = []
    for a,b,c,d in blocks:
        for i in (2,1,0):
            feats.append((raw[a+i]+raw[b+i]+raw[c+i]+raw[d+i])/4)
    return tuple(feats)


CUT = len(RING)*3


def identify(feat):
    outer, inner = feat[:CUT],feat[CUT:]
    distances = []
    for k,variants in MODELS.items():
        edge = min(dist(outer,m[:CUT]) for m in variants)/sqrt(CUT)
        center = min(dist(inner,m[CUT:]) for m in variants)/sqrt(len(inner))
        distances.append((edge + .20*min(center,50), k,edge,center))
    distances.sort()
    best,k,edge,center = distances[0]
    margin = distances[1][0]-best
    if edge>46 or margin<8 or (edge>32 and margin<16):
        return 0
    return k


def normalize(values):
    mean=sum(values)/len(values)
    norm=sqrt(max(1,sumprod(values,values)-len(values)*mean*mean))
    return tuple((v-mean)/norm for v in values)


PATTERNS={k:normalize(tuple(p)) for k,p in ICONS.items()}
INNER=tuple(i for i in range(49) if (i//7-3)**2+(i%7-3)**2<=7)
SHAPES={k:normalize(tuple(sum(p[3*i:3*i+3]) for i in INNER)) for k,p in ICONS.items()}


@lru_cache(6)
def samples(size):
    step=size/8
    result=[]
    for scale in (.35,.43,.52,.62,.74,.87,.98):
        half=scale*step*.94/7
        blocks=[]
        for r in range(-3,4):
            for col in range(-3,4):
                blocks.append(tuple(4*(round((r+dy)*half)*size+round((col+dx)*half))
                                    for dy in (-.24,.24) for dx in (-.24,.24)))
        result.append(blocks)
    return result


def icon(raw,size,i,base=0):
    start=4*(round((i//8+.5)*size/8)*size+round((i%8+.5)*size/8))
    scores={k:-1 for k in PATTERNS}
    for blocks in samples(size):
        data=[]
        for a,b,c,d in blocks:
            for channel in (2,1,0):
                j=start+channel
                data.append(raw[j+a]+raw[j+b]+raw[j+c]+raw[j+d])
        unit=normalize(data)
        for k,template in PATTERNS.items():
            scores[k]=max(scores[k],sumprod(unit,template))
    best,second=sorted(scores,key=scores.get,reverse=True)[:2]
    same=base==(best&7)
    if scores[best] >= (.82 if same else .85) and scores[best]-scores[second]>.08:
        return best
    # On the live board, light from the rim tints the whole ability icon.
    # Compare only the central luminance pattern, allowing a small vertical shift.
    if not base:
        shape={k:-1 for k in SHAPES}
        for dy in (0,round(size/160),-round(size/200)):
            for blocks in samples(size)[2:6]:
                values=[]
                for idx in INNER:
                    lum=0
                    for off in blocks[idx]:
                        q=start+off+4*dy*size
                        lum+=raw[q]+raw[q+1]+raw[q+2]
                    values.append(lum)
                unit=normalize(values)
                for k,template in SHAPES.items():
                    shape[k]=max(shape[k],sumprod(unit,template))
        first,next_best=sorted(shape,key=shape.get,reverse=True)[:2]
        if shape[first]>.86 and shape[first]-shape[next_best]>.12:
            rim=describe(raw,offsets(size)[i][:len(RING)])
            r,g,b=(sum(rim[j::3])/len(RING) for j in range(3))
            hero=first&7
            tint=(False, r>g+18 and r>b+15, r>b+30 and r>g+18,
                  r>g+28 and b>g+28, r>b+20 and g>b+8,
                  b>r+22, g>r+6 and b>r+6)
            if tint[hero]:
                return first
    return base


def read_board(raw, size):
    if len(raw) != size*size*4:
        raise ValueError('Неверный размер кадра')
    feats=[describe(raw,blocks) for blocks in offsets(size)]
    board=[identify(f) for f in feats]
    # Avoid an expensive icon search in menus and outside the minigame.
    if sum(bool(k) for k in board)<44:
        return tuple(board)
    for i,k in enumerate(board):
        if not k or k==1 or min(dist(feats[i][CUT:],m[CUT:]) for m in MODELS[k])>95:
            board[i]=icon(raw,size,i,k)
    return tuple(board)


def usable(board):
    known = [v&7 for v in board if v]
    return (len(board)==64 and len(known)>=48 and len(set(known))>=4
            and max(map(known.count,set(known)))<=32)
