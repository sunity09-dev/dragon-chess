"""Dragon Chess desktop assistant. Starts in read-only mode."""
import time
import traceback
import windows as win
from controller import Controller, confirms
from solver import SPELLS
from vision import COLORS, read_board, usable
import tkinter as tk

BG = '#101927'
FG = '#f2f6fc'
SUB = '#afc1d9'
MINT = '#62dfc6'
GOLD = '#ffd383'


class Panel:
    def __init__(self,root):
        self.root = root
        root.title('Драконьи шахматы')
        root.configure(bg=BG)
        root.resizable(False,False)
        root.attributes('-topmost',True)
        root.geometry(f'+{max(0,root.winfo_screenwidth()-305)}+110')
        self.canvas = tk.Canvas(root,width=274,height=498,bg=BG,highlightthickness=0)
        self.canvas.pack()
        self.cap = win.Capture()
        self.logic = Controller()
        self.last_display = None
        self.f8 = win.down(win.F8)
        self.positioned = None
        self.next_raise = 0
        self.active = False
        self.blocked = False
        self.last_cursor = None
        self.warn_until = 0
        self.warning = ''
        self.pending=None
        self.once=False
        self.result=''
        self.buttons=[]
        bar=tk.Frame(root,bg=BG)
        bar.pack(pady=(0,12))
        for once,title in ((True,'Один ход'),(False,'Старт  ·  F8')):
            b=tk.Button(bar,text=title,command=lambda once=once:self.request(once),
                        bg='#324766' if once else MINT,fg='white' if once else BG,
                        font=('Segoe UI',-14,'bold'),bd=0,width=12,pady=6,cursor='hand2')
            b.pack(side='left',padx=4)
            self.buttons.append(b)
        self.draw()
        root.after(40,self.tick)

    def request(self,once):
        if self.logic.auto or self.pending:
            self.pending=None
            self.logic.stop('Остановлено')
            self.result='Остановлено'
            return
        target=win.game(preview=True)
        if not target:
            self.warn('Покажите доску')
            return
        if win.higher_integrity(target[0]):
            self.warn('У игры повышены права')
            return
        self.result='Жду активное поле'
        self.once=once
        self.pending=(target,time.monotonic()+5)
        win.focus(target[0])

    def cancel(self,reason):
        self.pending=None
        self.logic.stop(reason)
        self.result=reason
        self.warn(reason)

    def place(self,box):
        if self.positioned!=box:
            # Keep the entire panel on the opponent's side of the screen.
            x = box.x+round(box.step*14.3)-140
            y = box.y+round(box.step*1.1)
            self.root.geometry(f'+{x}+{y}')
            self.positioned=box

    def draw(self):
        c,logic=self.canvas,self.logic
        board=logic.last or (0,)*64
        m=logic.move
        warning=self.warning if time.monotonic()<self.warn_until else ''
        busy=logic.auto or bool(self.pending)
        key=(board,m,logic.auto,logic.status,logic.sent,warning,busy,self.active,self.result,self.blocked)
        if self.last_display==key:
            return
        self.last_display=key
        self.root.title(f'Драконьи шахматы · {sum(bool(k) for k in board)}/64 · {logic.status} · {self.result}')
        self.buttons[1].configure(text='Стоп' if busy else 'Старт  ·  F8',bg=GOLD if busy else MINT,
                                  state='disabled' if self.blocked else 'normal')
        self.buttons[0].configure(state='disabled' if busy or self.blocked else 'normal')
        c.delete('all')

        def label(x,y,s,size=10,color=FG,bold=False,anchor='w'):
            c.create_text(x,y,text=s,font=('Segoe UI',-round(size*1.35),'bold' if bold else 'normal'),
                          fill=color,anchor=anchor)
        label(18,23,'АВТОИГРА' if logic.auto else 'ПОДСКАЗКИ',10,
              GOLD if logic.auto else MINT,True)
        label(255,23,f'{sum(bool(x) for x in board)} / 64',10,SUB,False,'e')
        label(18,55,warning or logic.status,12 if warning or not m else 16,FG,True)
        for k in range(8):
            label(50+27*k,89,chr(65+k),9,SUB,False,'center')
            label(21,115+27*k,str(k+1),9,SUB,False,'center')
        for i,k in enumerate(board):
            x,y=50+27*(i%8),115+27*(i//8)
            selected=m and i in (m.a,m.b)
            c.create_oval(x-10,y-10,x+10,y+10,fill=COLORS[k&7],
                          outline='white' if selected else BG,width=2)
            if k in SPELLS:
                label(x,y,'5+' if k&16 else '4',9,'white',True,'center')
        if m:
            coords=[50+27*(m.a%8),115+27*(m.a//8),50+27*(m.b%8),115+27*(m.b//8)]
            for width,color in ((7,BG),(3,'white')):
                c.create_line(*coords,width=width,fill=color,arrow='last',arrowshape=(9,11,5))
            detail=f'Ряд {m.longest}   ·   Волн {m.waves}   ·   Активаций {m.activated}'
        else:
            detail='Столбцы слева, ряды сверху'
        label(137,339,detail,9,SUB,False,'center')
        if m:
            if m.follow:
                a,b,length=m.follow
                label(137,364,f'Далее {chr(65+a%8)}{a//8+1} → {chr(65+b%8)}{b//8+1}   ·   Ряд {length}',10,MINT,True,'center')
            for y,what,items in ((359,'Создать',m.creates),(378,'Применить',m.casts)):
                if items:
                    k=max(items,key=lambda k:SPELLS[k][1])
                    label(137,y,what+' · '+SPELLS[k][0]+(f' +{len(items)-1}' if len(items)>1 else ''),9,MINT,True,'center')
        c.create_line(16,394,258,394,fill='#304157')
        label(17,411,'F10 или Esc    Стоп',10,FG,True)
        label(257,411,f'Ходов {logic.sent}',9,SUB,False,'e')
        if self.blocked:
            label(17,435,'У Dota повышенные права',10,GOLD,True)
            label(17,457,'Откройте Steam и Dota 2',10,FG)
            label(17,477,'без прав администратора.',10,FG)
        else:
            label(17,435,self.result or ('Игра активна' if self.active else 'Подсказки в фоне'),9,SUB,True)
            label(17,459,'Steam запрещает ботов.',10,GOLD)
            label(17,478,'Есть риск блокировки аккаунта.',10,GOLD)

    def warn(self,s):
        self.warning=s
        self.warn_until=time.monotonic()+1.5

    def tick(self):
        delay=33
        try:
            target=win.game()
            self.active=bool(target)
            if not self.active:
                target=win.game(preview=True)
                delay=120
            f8=win.key(win.F8)
            held=bool(f8&0x8000)
            toggle=bool(f8&0x8001) and not self.f8 and self.active
            self.f8=held
            stop=win.stop_key()
            was=self.logic.auto
            now=time.monotonic()
            self.blocked=bool(target and win.higher_integrity(target[0]))
            if self.blocked:
                if self.pending or was:
                    self.cancel('У игры повышены права')
                toggle=was=False
            if self.pending and (stop or toggle):
                self.cancel('Запуск отменён')
                toggle=False
            if toggle:
                self.once=False
            if not self.active and was:
                self.cancel('Dota потеряла фокус')
                was=False
            if was and self.last_cursor is not None and not stop:
                # The player's mouse takes priority even between two drags.
                if win.down(1) or win.down(2) or any(
                    abs(a-b)>12 for a,b in zip(win.cursor(),self.last_cursor)):
                    self.cancel('Мышь передана игроку')
                    was=False
            if not was:
                self.last_cursor=None
            board=()
            if target:
                self.place(target[1])
                if self.active and time.monotonic()>=self.next_raise:
                    win.raise_panel(self.root)
                    self.next_raise=time.monotonic()+1
                board=read_board(self.cap.grab(target[1]),target[1].size)
                if self.logic.absent_since is not None and now-self.logic.absent_since>1.5:
                    delay=100
            else:
                self.next_raise=0
                delay=120
            if self.pending:
                requested,deadline=self.pending
                if now>deadline or (target and target!=requested):
                    self.cancel('Не дождался игры')
                elif self.active and target==requested and usable(board) and not win.down(1):
                    self.pending=None
                    toggle=True
            if toggle and not was and not usable(board):
                self.warn('Сначала откройте поле')
                toggle=False
            self.logic.single=self.once
            move=self.logic.observe(target,board,time.monotonic(),toggle,stop)
            if self.logic.auto and not was:
                self.result='Один ход' if self.once else 'Автоигра запущена'
            if move and self.active and not held:
                # The last read must still agree after solving.
                box=target[1]
                if (win.game()==target and confirms(board,read_board(self.cap.grab(box),box.size),move)
                        and not win.stop_key()):
                    if win.drag(target,move):
                        self.last_cursor=box.center(move.b)
                        self.logic.submitted(time.monotonic())
                    else:
                        self.logic.stop('Ввод прерван')
            if was and not self.logic.auto:
                self.result=self.logic.status
                self.warn(self.logic.status)
        except Exception as exc:
            self.cancel(str(exc)[:27])
            traceback.print_exc()
            delay=600
        self.draw()
        self.root.after(delay,self.tick)


def main():
    root=tk.Tk()
    app=Panel(root)
    try:
        root.mainloop()
    finally:
        app.cap.close()


if __name__=='__main__':
    main()
