"""Windows desktop capture and ordinary mouse events. No game memory access."""
import ctypes as c
from ctypes import wintypes as w
import time
import os
from functools import lru_cache
from vision import layout

user = c.WinDLL('user32', use_last_error=True)
gdi = c.WinDLL('gdi32', use_last_error=True)
kernel = c.WinDLL('kernel32', use_last_error=True)
adv = c.WinDLL('advapi32', use_last_error=True)
P = c.c_void_p
I = c.c_int
U = c.c_uint
ref = c.byref


def api(lib,name,ret,*args):
    f = getattr(lib,name)
    f.restype, f.argtypes = ret,args
    return f


try:
    api(user,'SetProcessDpiAwarenessContext',I,P)(-4)
except AttributeError:
    user.SetProcessDPIAware()

foreground = api(user,'GetForegroundWindow',P)
find_window = api(user,'FindWindowW',P,w.LPCWSTR,w.LPCWSTR)
minimized = api(user,'IsIconic',I,P)
visible = api(user,'IsWindowVisible',I,P)
ancestor = api(user,'GetAncestor',P,P,U)
set_position = api(user,'SetWindowPos',I,P,P,I,I,I,I,U)


def raise_panel(widget):
    # Keep only our own panel above a newly focused borderless game.
    hwnd=ancestor(widget.winfo_id(),2)
    if hwnd:
        set_position(hwnd,-1,0,0,0,0,0x0013)  # TOPMOST, no activate/move/size

window_at = api(user,'WindowFromPoint',P,w.POINT)
get_pid = api(user,'GetWindowThreadProcessId',U,P,P)
open_process = api(kernel,'OpenProcess',P,U,I,U)
query_path = api(kernel,'QueryFullProcessImageNameW',I,P,U,w.LPWSTR,P)
close = api(kernel,'CloseHandle',I,P)
open_token = api(adv,'OpenProcessToken',I,P,U,P)
token_info = api(adv,'GetTokenInformation',I,P,I,P,U,P)
subauthority = api(adv,'GetSidSubAuthority',c.POINTER(U),P,U)
client_rect = api(user,'GetClientRect',I,P,P)
client_origin = api(user,'ClientToScreen',I,P,P)
get_title = api(user,'GetWindowTextW',I,P,w.LPWSTR,I)
get_dc = api(user,'GetDC',P,P)
release_dc = api(user,'ReleaseDC',I,P,P)
new_dc = api(gdi,'CreateCompatibleDC',P,P)
delete_dc = api(gdi,'DeleteDC',I,P)
new_bitmap = api(gdi,'CreateDIBSection',P,P,P,U,P,P,U)
select = api(gdi,'SelectObject',P,P,P)
delete = api(gdi,'DeleteObject',I,P)
copy = api(gdi,'BitBlt',I,P,I,I,I,I,P,I,I,U)
key = api(user,'GetAsyncKeyState',c.c_short,I)
pos = api(user,'GetCursorPos',I,P)
focus = api(user,'SetForegroundWindow',I,P)


class MouseInput(c.Structure):
    _fields_=[('dx',I),('dy',I),('data',U),('flags',U),('time',U),('extra',c.c_size_t)]


class Input(c.Structure):
    _fields_=[('kind',U),('mi',MouseInput)]


send_input = api(user,'SendInput',U,U,P,I)


def mouse(flags,x=0,y=0):
    event=Input(0,MouseInput(x,y,0,flags,0,0))
    c.set_last_error(0)
    if send_input(1,ref(event),c.sizeof(event)) != 1:
        raise OSError(f'SendInput · Win32 {c.get_last_error()}')
F8, F9, F10, ESC = 0x77, 0x78, 0x79, 0x1B


@lru_cache(8)
def integrity(pid):
    """Query only the process integrity label. Never change privileges."""
    handle=open_process(0x1000,0,pid)
    if not handle:
        return None
    token=P()
    try:
        if not open_token(handle,8,ref(token)):  # TOKEN_QUERY
            return None
        data=c.create_string_buffer(256)
        used=U()
        if not token_info(token,25,data,len(data),ref(used)):  # TokenIntegrityLevel
            return None
        return subauthority(P.from_buffer(data),0)[0]
    finally:
        if token.value:
            close(token)
        close(handle)


def higher_integrity(hwnd):
    pid=U()
    get_pid(hwnd,ref(pid))
    own,other=integrity(os.getpid()),integrity(pid.value)
    return own is not None and other is not None and other>own


def down(k):
    return bool(key(k) & 0x8000)


def stop_key():
    # Also accept short taps reported between two capture frames.
    return any(key(k) & 0x8001 for k in (F10,ESC,F9)) or any(
        down(k) for k in (0x12,0x11,0x5b,0x5c))


def game(*, preview=False):
    hwnd=find_window(None,'Dota 2') if preview else foreground()
    if not hwnd or minimized(hwnd) or not visible(hwnd):
        return None
    title=c.create_unicode_buffer(256)
    get_title(hwnd,title,256)
    if title.value.strip().lower()!='dota 2':
        return None
    pid=U()
    get_pid(hwnd,ref(pid))
    handle=open_process(0x1000,0,pid.value)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        path=c.create_unicode_buffer(2048)
        size=U(len(path))
        if not query_path(handle,0,path,ref(size)) or not path.value.lower().endswith('\\dota2.exe'):
            return None
    finally:
        close(handle)
    r,p=w.RECT(),w.POINT()
    if not client_rect(hwnd,ref(r)) or not client_origin(hwnd,ref(p)):
        return None
    if r.bottom<640 or r.right<960:
        return None
    box=layout(p.x,p.y,r.right,r.bottom)
    if preview and any(window_at(w.POINT(*box.center(i)))!=hwnd for i in (0,7,27,36,56,63)):
        return None
    return hwnd,box


class Capture:
    def __init__(self):
        self.dc=self.bmp=self.prev=self.screen=None
        self.size=0

    def close(self):
        if self.prev:
            select(self.dc,self.prev)
        if self.bmp:
            delete(self.bmp)
        if self.dc:
            delete_dc(self.dc)
        if self.screen:
            release_dc(None,self.screen)
        self.__init__()

    def prepare(self,size):
        self.close()
        self.screen=get_dc(None)
        self.dc=new_dc(self.screen)
        # BITMAPINFOHEADER: negative height specifies a top-down DIB.
        hdr=(U*11)(40,size,-size,1 | (32<<16))
        self.bits=P()
        self.bmp=new_bitmap(self.screen,hdr,0,ref(self.bits),None,0)
        if self.bmp and self.dc:
            self.prev=select(self.dc,self.bmp)
        if not all((self.screen,self.dc,self.prev,self.bits.value)):
            self.close()
            raise OSError('Не удалось создать буфер экрана')
        self.size=size

    def grab(self,box):
        n=box.size
        if n!=self.size:
            self.prepare(n)
        if not copy(self.dc,0,0,n,n,self.screen,box.x,box.y,0x40CC0020):
            self.close()
            raise OSError('Экран недоступен')
        gdi.GdiFlush()
        return c.string_at(self.bits,n*n*4)


def cursor():
    p=w.POINT()
    if not pos(ref(p)):
        raise OSError('Курсор недоступен')
    return p.x,p.y


def move_to(x,y):
    # Absolute coordinates across the entire Windows virtual desktop.
    left,top,width,height=(user.GetSystemMetrics(k) for k in (76,77,78,79))
    if not (left<=x<left+width and top<=y<top+height):
        raise ValueError('Поле за пределами рабочего стола')
    mouse(0xC001, int((x-left+.5)*65536/width),int((y-top+.5)*65536/height))


def drag(target,move):
    hwnd,box=target
    x,y=box.center(move.a)
    tx,ty=box.center(move.b)
    if abs(move.a//8-move.b//8)+abs(move.a%8-move.b%8)!=1:
        return False

    def allowed():
        return (not stop_key() and not down(F8) and game()==target
                and all(window_at(w.POINT(*point))==hwnd for point in ((x,y),(tx,ty))))

    def near(point):
        return max(abs(a-b) for a,b in zip(cursor(),point))<=5

    if not allowed() or down(1) or down(2):
        return False
    move_to(x,y)
    time.sleep(.06)
    if not near((x,y)):
        raise OSError('Курсор не встал на клетку')
    if not allowed() or down(1) or down(2):
        return False
    mouse(2)
    try:
        time.sleep(.045)
        last=x,y
        for k in range(1,7):
            if not allowed() or not near(last):
                return False
            last=round(x+(tx-x)*k/6), round(y+(ty-y)*k/6)
            move_to(*last)
            time.sleep(.016)
        time.sleep(.035)
        return allowed() and near(last)
    finally:
        mouse(4)
