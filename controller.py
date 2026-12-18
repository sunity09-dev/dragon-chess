"""Screen observations and input decisions. Timers use a monotonic clock."""
from collections import deque
from solver import choose, matches
from vision import usable


def different(a,b):
    return sum((x&7)!=(y&7) for x,y in zip(a,b) if x and y)


def confirms(old, fresh, move):
    """The pair and the line it forms must still be visible on a fresh capture."""
    if not usable(fresh) or different(old,fresh) or matches(fresh,8):
        return False
    a,b=move.a,move.b
    if not fresh[a] or not fresh[b] or (fresh[a],fresh[b])!=(old[a],old[b]):
        return False
    swapped=list(fresh)
    swapped[a],swapped[b]=swapped[b],swapped[a]
    return bool(matches(swapped,8))


class Controller:
    def __init__(self):
        self.target = self.last = self.move = None
        self.auto = False
        self.since = self.cooldown = 0
        self.absent_since = None
        self.sent = 0
        self.previous = self.last_pair = None
        self.rejected = set()
        self.stable = deque(maxlen=3)
        self.status = 'Откройте Dota 2'
        self.single = False

    def stop(self,message):
        self.auto = False
        self.previous = self.last = self.move = self.last_pair = None
        self.absent_since=None
        self.rejected.clear()
        self.stable.clear()
        self.status = message

    def observe(self,target,board,now,toggle=False,halt=False):
        if not target or target != self.target:
            self.target = target
            self.stop('Откройте Dota 2' if not target else 'Ищу поле')
            if not target:
                return
        if halt or (toggle and self.auto):
            self.stop('Автоигра выключена')
            return

        self.move = None
        self.last = tuple(board)
        if not usable(board):
            self.stable.clear()
            if self.absent_since is None:
                self.absent_since=now
            elapsed=now-self.absent_since
            self.status='Жду игровое поле'
            if self.auto:
                self.status=('Жду окончания эффекта' if elapsed<1.5
                             else f'Жду раунд · {int(elapsed)} с')
                if self.single and elapsed>8:
                    self.stop('Один ход завершён')
            return

        # A long spell or round transition invalidates the last input and
        # the list of rejected moves. Re-read everything before resuming.
        if self.absent_since is not None and now-self.absent_since>=1.5 and self.auto:
            if self.single:
                self.stop('Один ход завершён')
                return
            self.previous=self.last_pair=None
            self.rejected.clear()
            self.cooldown=now+.40
        self.absent_since=None
        count=sum(bool(k) for k in board)
        if toggle:
            self.auto = True
            self.previous = self.last_pair = None
            self.rejected.clear()
            self.sent = 0
            self.cooldown = now+.36
        if matches(board,8):
            self.stable.clear()
            self.status = 'Жду окончания каскада'
            return

        # A glint can hide a gem for a single frame. Never invent its color:
        # only solve on cells which were readable throughout the short window.
        if self.stable and any(different(b,board) for b in self.stable):
            self.stable.clear()
        if not self.stable:
            self.since = now
        self.stable.append(tuple(board))
        wait = .10 if count>=59 else .30
        if len(self.stable)<3 or now-self.since<wait:
            self.status = 'Жду остановки камней'
            return
        reliable=tuple(c if c==a==b else 0 for a,b,c in zip(*self.stable))
        if not usable(reliable):
            self.status = 'Жду чётких клеток'
            return

        if self.previous is not None:
            changed=different(self.previous,reliable)
            if changed<2:
                self.status='Жду результата хода'
                # Count only time on a stable, unchanged board. Never expire
                # this timer while cells are falling or a spell is playing.
                if now-max(self.cooldown,self.since)<1.45:
                    return
                if self.last_pair:
                    self.rejected.add(self.last_pair)
                if self.single or len(self.rejected)>=3:
                    self.stop('Нет отклика на ход')
                    return
            else:
                self.rejected.clear()
                self.previous=None
                self.last_pair=None
                if self.single:
                    self.stop('Доска изменилась')
                    return

        self.move=choose(reliable,8,frozenset(self.rejected))
        if not self.move:
            self.status='Жду доступный ход'
            if self.single and self.auto and now-self.since>15:
                self.stop('Ходов не найдено')
            return
        m=self.move
        self.status=f'{chr(65+m.a%8)}{1+m.a//8}  →  {chr(65+m.b%8)}{1+m.b//8}'
        if self.auto and now>=self.cooldown:
            return m

    def submitted(self,now):
        self.previous = self.last
        self.last_pair = (self.move.a,self.move.b)
        self.stable.clear()
        self.cooldown = now+.30
        self.move = None
        self.sent += 1
        self.status = 'Жду результата хода'
