#!/usr/bin/env python3
"""SSH-friendly interactive terminal interface for Linux Server Toolkit."""
import curses
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

CLI = os.environ.get("ST_CLI_PATH", "/usr/local/bin/server-tools")
if not Path(CLI).exists():
    CLI = str(Path(__file__).resolve().parents[1] / "bin" / "server-tools")

MENU = [
    ("Dashboard", "dashboard"),
    ("System diagnostics", "doctor"),
    ("System information", "system"),
    ("Backup manager", "backup"),
    ("Encrypted Vault", "vault"),
    ("SSL certificates", "ssl"),
    ("Maintenance & updates", "maintenance"),
    ("Security scan", "security"),
    ("Network speed test", "network"),
    ("Mail / SpamAssassin", "spam"),
    ("Cloud Vault sync", "cloud"),
    ("Exit", "exit"),
]

def dashboard(stdscr):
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
            ("Hostname", platform.node()),
            ("Operating system", platform.platform()),
            ("Uptime", time.strftime("%d days, %H:%M", time.gmtime(uptime))),
            ("Memory", f"{used/1024**3:.1f} / {mem['MemTotal']/1024**3:.1f} GiB"),
            ("Root filesystem", f"{disk.used/1024**3:.1f} / {disk.total/1024**3:.1f} GiB"),
        ]
    except Exception as exc:
        rows = [("Dashboard error", str(exc))]
    stdscr.addstr(1, 3, "SERVER OVERVIEW", curses.A_BOLD)
    for i, (k, v) in enumerate(rows, 3):
        stdscr.addstr(i, 4, f"{k:<20} {v}"[:w-8])
    stdscr.addstr(h-1, 2, "Any key: return")
    stdscr.refresh()
    stdscr.getch()

def ask(stdscr, prompt):
    h, w = stdscr.getmaxyx()
    stdscr.addstr(h-3, 2, " " * (w-4))
    stdscr.addstr(h-3, 2, prompt[:w-5])
    curses.echo()
    curses.curs_set(1)
    stdscr.refresh()
    raw = stdscr.getstr(h-3, min(w-3, len(prompt)+2), max(1, w-len(prompt)-5))
    curses.noecho()
    curses.curs_set(0)
    return raw.decode(errors="replace").strip()

def confirm(stdscr, prompt):
    h, w = stdscr.getmaxyx()
    stdscr.addstr(h-3, 2, " " * (w-4))
    stdscr.addstr(h-3, 2, (prompt + " [y/N]")[:w-5], curses.A_BOLD)
    stdscr.refresh()
    return stdscr.getch() in (ord("y"), ord("Y"))

def run(stdscr, args):
    curses.def_prog_mode()
    curses.endwin()
    print("\n$ " + " ".join(args), flush=True)
    try:
        subprocess.run(args, check=False)
    except OSError as exc:
        print(f"\nUnable to run command: {exc}")
    print("\nPress Enter to return to the toolkit menu...", flush=True)
    try:
        input()
    except EOFError:
        pass
    curses.reset_prog_mode()
    stdscr.refresh()

def choose(stdscr, title, choices):
    selected = 0
    while True:
        h, w = stdscr.getmaxyx()
        stdscr.erase()
        stdscr.addstr(1, 3, title, curses.A_BOLD)
        for i, (label, args) in enumerate(choices):
            attr = curses.A_REVERSE if i == selected else curses.A_NORMAL
            stdscr.addstr(3+i, 5, ("› " if i == selected else "  ") + label[:w-10], attr)
        stdscr.addstr(h-1, 2, "Up/Down Navigate   Enter Select   Esc Back")
        stdscr.refresh()
        ch = stdscr.getch()
        if ch in (curses.KEY_UP, ord("k")):
            selected = (selected-1) % len(choices)
        elif ch in (curses.KEY_DOWN, ord("j")):
            selected = (selected+1) % len(choices)
        elif ch == 27:
            return
        elif ch in (10, 13, curses.KEY_ENTER):
            label, args = choices[selected]
            if args is None:
                path = ask(stdscr, "Full path to archive: ")
                if path:
                    run(stdscr, [CLI, "backup", "verify", path])
                continue
            if args[-1] in ("--apply", "mysql", "init") and not confirm(stdscr, "Continue: " + label + "?"):
                continue
            if args == ["vault", "delete"]:
                name = ask(stdscr, "Vault entry name: ")
                if not name:
                    continue
                args = args + [name]
            run(stdscr, [CLI] + args)

def action(stdscr, key):
    if key == "dashboard":
        dashboard(stdscr)
    elif key == "doctor":
        run(stdscr, [CLI, "doctor"])
    elif key == "system":
        run(stdscr, [CLI, "system", "info"])
    elif key == "backup":
        choose(stdscr, "BACKUP MANAGER", [
            ("Backup web files", ["backup", "web"]),
            ("Backup mail", ["backup", "mail"]),
            ("Backup /etc", ["backup", "etc"]),
            ("Backup MySQL/MariaDB", ["backup", "mysql"]),
            ("Verify an archive", None),
            ("Preview retention cleanup", ["backup", "prune", "30"]),
            ("Apply retention cleanup", ["backup", "prune", "30", "--apply"]),
        ])
    elif key == "vault":
        choose(stdscr, "ENCRYPTED VAULT", [
            ("Open interactive Vault session", ["vault", "session"]),
            ("Initialize new Vault", ["vault", "init"]),
            ("List Vault entries", ["vault", "list"]),
            ("Delete a Vault entry", ["vault", "delete"]),
        ])
    elif key == "ssl":
        choose(stdscr, "SSL CERTIFICATES", [
            ("Certificate status", ["ssl", "status"]),
            ("Renewal simulation", ["ssl", "renew", "--dry-run"]),
            ("Live renewal", ["ssl", "renew", "--apply"]),
        ])
    elif key == "maintenance":
        choose(stdscr, "MAINTENANCE", [
            ("Check available updates", ["maintenance", "updates"]),
            ("Apply regular upgrades", ["maintenance", "upgrade", "--apply"]),
        ])
    elif key == "security":
        path = ask(stdscr, "Absolute path to scan: ")
        if path.startswith("/") and confirm(stdscr, "Scan " + path + "?"):
            run(stdscr, [CLI, "security", "scan", path])
    elif key == "network":
        run(stdscr, [CLI, "network", "speedtest"])
    elif key == "spam":
        root = ask(stdscr, "Mail root (blank = auto-detect): ")
        args = [CLI, "spam", "learn"] + ([root] if root else [])
        if confirm(stdscr, "Start SpamAssassin learning?"):
            run(stdscr, args)
    elif key == "cloud":
        src = ask(stdscr, "Encrypted .vault snapshot path: ")
        remote = ask(stdscr, "Configured rclone remote:path: ")
        if src.endswith(".vault") and remote and confirm(stdscr, "Upload encrypted snapshot?"):
            run(stdscr, [CLI, "cloud", "push-vault", src, remote])

def main(stdscr):
    curses.curs_set(0)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    selected = 0
    while True:
        h, w = stdscr.getmaxyx()
        stdscr.erase()
        stdscr.addstr(1, 3, "LINUX SERVER TOOLKIT", curses.color_pair(1) | curses.A_BOLD)
        stdscr.addstr(2, 3, "Interactive server administration", curses.A_DIM)
        for i, (label, key) in enumerate(MENU):
            attr = curses.A_REVERSE if i == selected else curses.A_NORMAL
            stdscr.addstr(4+i, 5, ("› " if i == selected else "  ") + label[:w-10], attr)
        stdscr.addstr(h-2, 3, "Up/Down Navigate   Enter Open   Q Quit   ? Dashboard")
        stdscr.refresh()
        ch = stdscr.getch()
        if ch in (curses.KEY_UP, ord("k")):
            selected = (selected-1) % len(MENU)
        elif ch in (curses.KEY_DOWN, ord("j")):
            selected = (selected+1) % len(MENU)
        elif ch in (ord("q"), ord("Q")):
            return
        elif ch == ord("?"):
            dashboard(stdscr)
        elif ch in (10, 13, curses.KEY_ENTER):
            key = MENU[selected][1]
            if key == "exit":
                return
            action(stdscr, key)

if __name__ == "__main__":
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Interactive UI requires a terminal. Run: server-tools ui", file=sys.stderr)
        raise SystemExit(2)
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
