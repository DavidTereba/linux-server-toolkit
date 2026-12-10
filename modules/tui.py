#!/usr/bin/env python3
"""Persistent curses UI. Commands run in an embedded pseudo-terminal."""
import curses
import errno
import fcntl
import os
import platform
import pty
import re
import select
import shutil
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path

CLI = os.environ.get("ST_CLI_PATH", "/usr/local/bin/server-tools")
if not Path(CLI).exists():
    CLI = str(Path(__file__).resolve().parents[1] / "bin" / "server-tools")

MENU = [
    ("Dashboard", "dashboard"), ("System diagnostics", "doctor"),
    ("System information", "system"), ("Backup manager", "backup"),
    ("Encrypted Vault", "vault"), ("SSL certificates", "ssl"),
    ("Maintenance & updates", "maintenance"), ("Security scan", "security"),
    ("Network speed test", "network"), ("Mail / SpamAssassin", "spam"),
    ("Cloud Vault sync", "cloud"), ("Exit", "exit"),
]
BACK = ("← Back", None)
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
PERCENT = re.compile(r"(?<!\d)(100|[1-9]?\d)%")

def safe_add(win, y, x, text, attr=0):
    h, w = win.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    try:
        win.addnstr(y, max(0, x), str(text).replace("\x00", "")[:max(0, w-max(0,x)-1)], max(0,w-max(0,x)-1), attr)
    except curses.error:
        pass

def draw_dashboard(stdscr):
    stdscr.erase()
    h, w = stdscr.getmaxyx()
    try:
        uptime = float(Path("/proc/uptime").read_text().split()[0])
        mem = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, val = line.split(":", 1)
            mem[k] = int(val.strip().split()[0]) * 1024
        used = mem["MemTotal"] - mem.get("MemAvailable", 0)
        disk = shutil.disk_usage("/")
        rows = [
            ("Hostname", platform.node()), ("Operating system", platform.platform()),
            ("Uptime", time.strftime("%d days, %H:%M", time.gmtime(uptime))),
            ("Memory", f"{used/1024**3:.1f} / {mem['MemTotal']/1024**3:.1f} GiB"),
            ("Root filesystem", f"{disk.used/1024**3:.1f} / {disk.total/1024**3:.1f} GiB"),
        ]
    except Exception as exc:
        rows = [("Dashboard error", exc)]
    safe_add(stdscr,1,3,"SERVER OVERVIEW",curses.A_BOLD)
    for i,(k,v) in enumerate(rows,3):
        safe_add(stdscr,i,4,f"{k:<20} {v}")
    safe_add(stdscr,h-1,2,"Enter / Back: return")
    stdscr.refresh()

def choose(stdscr, title, choices):
    # Back is a real menu item: keyboard-only navigation is sufficient.
    options = list(choices) + [BACK]
    selected = 0
    while True:
        h,w=stdscr.getmaxyx()
        stdscr.erase()
        safe_add(stdscr,1,3,title,curses.A_BOLD)
        for i,(label,args) in enumerate(options):
            safe_add(stdscr,3+i,5,("› " if i==selected else "  ")+label,
                     curses.A_REVERSE if i==selected else (curses.A_DIM if args is None else 0))
        safe_add(stdscr,h-1,2,"↑/↓ Navigate   Enter Select   Esc Back")
        stdscr.refresh()
        ch=stdscr.getch()
        if ch in (curses.KEY_UP,ord("k")): selected=(selected-1)%len(options)
        elif ch in (curses.KEY_DOWN,ord("j")): selected=(selected+1)%len(options)
        elif ch==27: return
        elif ch in (10,13,curses.KEY_ENTER):
            label,args=options[selected]
            if args is None: return
            yield_action(stdscr,label,args)

def yield_action(stdscr,label,args):
    if args == ["backup","verify"]:
        path=ask(stdscr,"Full path to archive: ")
        if path: run_embedded(stdscr,[CLI,"backup","verify",path],label)
        return
    if args == ["vault","delete"]:
        name=ask(stdscr,"Vault entry name: ")
        if not name: return
        args=args+[name]
    if args and args[-1] in ("--apply","mysql","init"):
        if not confirm_menu(stdscr,"Confirm: "+label+"?"): return
    run_embedded(stdscr,[CLI]+args,label)

def ask(stdscr,prompt):
    h,w=stdscr.getmaxyx()
    value=""
    while True:
        stdscr.erase()
        safe_add(stdscr,h//2-1,3,prompt,curses.A_BOLD)
        safe_add(stdscr,h//2+1,3,value+"_")
        safe_add(stdscr,h-1,2,"Enter: accept   Esc: cancel")
        stdscr.refresh()
        ch=stdscr.getch()
        if ch in (10,13,curses.KEY_ENTER): return value.strip()
        if ch==27: return ""
        if ch in (curses.KEY_BACKSPACE,127,8): value=value[:-1]
        elif 32<=ch<=126 and len(value)<max(1,w-10): value+=chr(ch)

def confirm_menu(stdscr,prompt):
    choice=1 # No is the safe default
    while True:
        h,w=stdscr.getmaxyx()
        stdscr.erase()
        safe_add(stdscr,h//2-2,3,prompt,curses.A_BOLD)
        for i,label in enumerate(("Yes","No")):
            safe_add(stdscr,h//2+i,5,("› " if choice==i else "  ")+label,
                     curses.A_REVERSE if choice==i else 0)
        safe_add(stdscr,h-1,2,"↑/↓ Select   Enter Confirm   Esc Cancel")
        stdscr.refresh()
        ch=stdscr.getch()
        if ch in (curses.KEY_UP,curses.KEY_DOWN): choice=1-choice
        elif ch in (27,): return False
        elif ch in (10,13,curses.KEY_ENTER): return choice==0

def _claim_controlling_tty():
    """Make the child PTY its controlling terminal (getpass reads /dev/tty)."""
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)

def run_embedded(stdscr,argv,label):
    """Run an interactive command on a PTY while keeping curses visible."""
    master,slave=pty.openpty()
    h,w=stdscr.getmaxyx()
    try:
        fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack("HHHH",max(10,h-5),max(40,w-2),0,0))
        proc=subprocess.Popen(
            argv, stdin=slave, stdout=slave, stderr=slave, close_fds=True,
            start_new_session=True, preexec_fn=_claim_controlling_tty,
        )
    except Exception as exc:
        os.close(master); os.close(slave)
        show_message(stdscr,"Unable to start",str(exc)); return
    os.close(slave)
    os.set_blocking(master,False)
    transcript=""
    lines=[]
    percent=None
    started=time.monotonic()
    scroll=0
    stdscr.timeout(100)
    while True:
        try:
            ready,_,_=select.select([master],[],[],0)
            if ready:
                chunk=os.read(master,65536).decode(errors="replace")
                if chunk:
                    transcript+=chunk
                    clean=ANSI.sub("",transcript).replace("\r","\n")
                    lines=clean.splitlines()
                    matches=PERCENT.findall(clean)
                    if matches: percent=int(matches[-1])
                    if len(lines)>2000: lines=lines[-2000:]
        except (OSError,UnicodeError) as exc:
            if isinstance(exc,OSError) and exc.errno not in (errno.EIO,errno.EBADF): pass
        status=proc.poll()
        stdscr.erase()
        safe_add(stdscr,0,2,label+"  |  Running" if status is None else label+"  |  Finished",curses.A_BOLD)
        view_h=max(1,h-5)
        tail=lines[-view_h-scroll if scroll else None:len(lines)-scroll if scroll else None]
        for i,line in enumerate(tail[-view_h:]):
            safe_add(stdscr,2+i,2,line)
        if status is None:
            elapsed=int(time.monotonic()-started)
            bar_w=max(10,min(40,w-20))
            if percent is None:
                pos=int((time.monotonic()-started)*8)%(bar_w-1)
                bar="["+" "*bar_w+"]"
                bar=bar[:pos+1]+"█"+bar[pos+2:]
                caption="Working… (progress not reported by this command)"
            else:
                filled=round(bar_w*percent/100)
                bar="["+"█"*filled+" "*(bar_w-filled)+"]"
                caption=f"{percent}%"
            safe_add(stdscr,h-3,2,f"{caption}  {bar}  {elapsed}s")
            safe_add(stdscr,h-1,2,"Input is sent to the running command   ↑/↓ scroll   Ctrl+C interrupt")
        else:
            safe_add(stdscr,h-3,2,f"Exit code: {status}")
            safe_add(stdscr,h-1,2,"Enter / Back: return to menu   ↑/↓ scroll")
        stdscr.refresh()
        ch=stdscr.getch()
        if ch==curses.KEY_UP: scroll=min(max(0,len(lines)-view_h),scroll+1)
        elif ch==curses.KEY_DOWN: scroll=max(0,scroll-1)
        elif ch==curses.KEY_PPAGE: scroll=min(max(0,len(lines)-view_h),scroll+view_h)
        elif ch==curses.KEY_NPAGE: scroll=max(0,scroll-view_h)
        elif status is None:
            if ch==3:
                try: proc.send_signal(2)
                except ProcessLookupError: pass
            elif ch!=-1:
                try:
                    if ch in (10,13,curses.KEY_ENTER): os.write(master,b"\n")
                    elif ch in (curses.KEY_BACKSPACE,127,8): os.write(master,b"\x7f")
                    elif ch==27: os.write(master,b"\x1b")
                    elif 0<=ch<256: os.write(master,bytes([ch]))
                except OSError: pass
        elif ch in (10,13,curses.KEY_ENTER,27):
            break
    stdscr.timeout(-1)
    try: os.close(master)
    except OSError: pass
    if proc.poll() is None: proc.terminate()

def show_message(stdscr,title,message):
    h,w=stdscr.getmaxyx(); stdscr.erase()
    safe_add(stdscr,2,3,title,curses.A_BOLD); safe_add(stdscr,4,3,message)
    safe_add(stdscr,h-1,2,"Enter / Back: return"); stdscr.refresh()
    stdscr.getch()

def action(stdscr,key):
    if key=="dashboard":
        draw_dashboard(stdscr); stdscr.getch()
    elif key=="doctor": run_embedded(stdscr,[CLI,"doctor"],"System diagnostics")
    elif key=="system": run_embedded(stdscr,[CLI,"system","info"],"System information")
    elif key=="backup":
        choose(stdscr,"BACKUP MANAGER",[
            ("Backup web files",["backup","web"]),("Backup mail",["backup","mail"]),
            ("Backup /etc",["backup","etc"]),("Backup MySQL/MariaDB",["backup","mysql"]),
            ("Verify an archive",["backup","verify"]),
            ("Preview retention cleanup",["backup","prune","30"]),
            ("Apply retention cleanup",["backup","prune","30","--apply"])])
    elif key=="vault":
        choose(stdscr,"ENCRYPTED VAULT",[
            ("Open interactive Vault session",["vault","session"]),
            ("Initialize new Vault",["vault","init"]),("List Vault entries",["vault","list"]),
            ("Delete a Vault entry",["vault","delete"])])
    elif key=="ssl":
        choose(stdscr,"SSL CERTIFICATES",[
            ("Certificate status",["ssl","status"]),("Renewal simulation",["ssl","renew","--dry-run"]),
            ("Live renewal",["ssl","renew","--apply"])])
    elif key=="maintenance":
        choose(stdscr,"MAINTENANCE",[
            ("Check available updates",["maintenance","updates"]),
            ("Apply regular upgrades",["maintenance","upgrade","--apply"])])
    elif key=="security":
        path=ask(stdscr,"Absolute path to scan:")
        if path.startswith("/") and confirm_menu(stdscr,"Start security scan?"):
            run_embedded(stdscr,[CLI,"security","scan",path],"Security scan")
    elif key=="network": run_embedded(stdscr,[CLI,"network","speedtest"],"Network speed test")
    elif key=="spam":
        root=ask(stdscr,"Mail root (blank = auto-detect):")
        if confirm_menu(stdscr,"Start SpamAssassin learning?"):
            run_embedded(stdscr,[CLI,"spam","learn"]+([root] if root else []),"SpamAssassin learning")
    elif key=="cloud":
        src=ask(stdscr,"Encrypted .vault snapshot path:")
        remote=ask(stdscr,"Configured rclone remote:path:")
        if src.endswith(".vault") and remote and confirm_menu(stdscr,"Upload encrypted snapshot?"):
            run_embedded(stdscr,[CLI,"cloud","push-vault",src,remote],"Cloud Vault sync")

def main(stdscr):
    curses.curs_set(0)
    curses.start_color(); curses.use_default_colors()
    curses.init_pair(1,curses.COLOR_CYAN,-1)
    selected=0
    options=list(MENU)
    while True:
        h,w=stdscr.getmaxyx(); stdscr.erase()
        safe_add(stdscr,1,3,"LINUX SERVER TOOLKIT",curses.color_pair(1)|curses.A_BOLD)
        safe_add(stdscr,2,3,"Interactive server administration",curses.A_DIM)
        for i,(label,key) in enumerate(options):
            safe_add(stdscr,4+i,5,("› " if i==selected else "  ")+label,
                     curses.A_REVERSE if i==selected else (curses.A_DIM if key=="exit" else 0))
        safe_add(stdscr,h-2,3,"↑/↓ Navigate   Enter Open   Q Quit   ? Dashboard")
        stdscr.refresh(); ch=stdscr.getch()
        if ch in (curses.KEY_UP,ord("k")): selected=(selected-1)%len(options)
        elif ch in (curses.KEY_DOWN,ord("j")): selected=(selected+1)%len(options)
        elif ch in (ord("q"),ord("Q")): return
        elif ch==ord("?"): draw_dashboard(stdscr); stdscr.getch()
        elif ch in (10,13,curses.KEY_ENTER):
            key=options[selected][1]
            if key=="exit": return
            action(stdscr,key)

if __name__=="__main__":
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Interactive UI requires a terminal. Run: server-tools ui",file=sys.stderr)
        raise SystemExit(2)
    try: curses.wrapper(main)
    except KeyboardInterrupt: pass
