#!/usr/bin/env python3
"""Local-first encrypted Vault. Requires libsodium (libsodium23 on Debian/Ubuntu)."""
import argparse
import ctypes
import ctypes.util
import getpass
import fcntl
import termios
import json
import os
import select
import shutil
import sqlite3
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("ST_VAULT_PATH", "/var/lib/server-tools/vault/vault.sqlite3"))
FORMAT_VERSION = 1
KEY_BYTES, SALT_BYTES, NONCE_BYTES = 32, 16, 24
OPSLIMIT, MEMLIMIT = 2, 64 * 1024 * 1024



@contextmanager
def vault_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    lock_path = path.with_suffix(path.suffix + ".lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    os.chmod(lock_path, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Vault is already open in another session or command.") from exc
        yield
    finally:
        os.close(fd)


def session_getpass(prompt: str, timeout: float) -> str:
    """Read a hidden value in a foreground session, respecting the idle timeout."""
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    new = termios.tcgetattr(fd)
    new[3] &= ~(termios.ECHO | termios.ICANON)
    new[6][termios.VMIN] = 0
    new[6][termios.VTIME] = 0
    chars = []
    sys.stdout.write(prompt)
    sys.stdout.flush()
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, new)
        while True:
            ready, _, _ = select.select([fd], [], [], max(0.0, timeout))
            if not ready:
                raise TimeoutError("Vault session timed out while waiting for input.")
            char = os.read(fd, 1)
            if char in (b"\n", b"\r"):
                break
            if char in (b"\x7f", b"\x08"):
                if chars:
                    chars.pop()
                continue
            if char == b"\x04":
                raise EOFError
            chars.append(char)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write("\n")
        sys.stdout.flush()
    return b"".join(chars).decode()


def sodium_lib():
    name = ctypes.util.find_library("sodium")
    if not name:
        raise RuntimeError("libsodium not found. Install package 'libsodium23' (and ensure it is available to the system linker).")
    lib = ctypes.cdll.LoadLibrary(name)
    if lib.sodium_init() < 0:
        raise RuntimeError("libsodium initialization failed")
    return lib


def derive(lib, password: str, salt: bytes) -> bytes:
    out = ctypes.create_string_buffer(KEY_BYTES)
    fn = lib.crypto_pwhash
    fn.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_char_p, ctypes.c_ulonglong,
                   ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_size_t, ctypes.c_int]
    fn.restype = ctypes.c_int
    password_buf = ctypes.create_string_buffer(password.encode())
    salt_buf = ctypes.create_string_buffer(salt)
    if fn(out, KEY_BYTES, password_buf, len(password.encode()), salt_buf, OPSLIMIT, MEMLIMIT, 2) != 0:
        raise RuntimeError("Argon2id key derivation failed (insufficient memory?)")
    return out.raw


def encrypt(lib, key: bytes, nonce: bytes, plaintext: bytes) -> bytes:
    out = ctypes.create_string_buffer(len(plaintext) + 16)
    out_len = ctypes.c_ulonglong()
    fn = lib.crypto_aead_xchacha20poly1305_ietf_encrypt
    fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulonglong), ctypes.c_void_p,
                   ctypes.c_ulonglong, ctypes.c_void_p, ctypes.c_ulonglong,
                   ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    fn.restype = ctypes.c_int
    plain_buf = ctypes.create_string_buffer(plaintext)
    nonce_buf = ctypes.create_string_buffer(nonce)
    key_buf = ctypes.create_string_buffer(key)
    if fn(out, ctypes.byref(out_len), plain_buf, len(plaintext), None, 0, None, nonce_buf, key_buf) != 0:
        raise RuntimeError("Vault encryption failed")
    return out.raw[:out_len.value]


def decrypt(lib, key: bytes, nonce: bytes, ciphertext: bytes) -> bytes:
    out = ctypes.create_string_buffer(max(1, len(ciphertext) - 16))
    out_len = ctypes.c_ulonglong()
    fn = lib.crypto_aead_xchacha20poly1305_ietf_decrypt
    fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulonglong), ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_void_p,
                   ctypes.c_ulonglong, ctypes.c_void_p, ctypes.c_void_p]
    fn.restype = ctypes.c_int
    cipher_buf = ctypes.create_string_buffer(ciphertext)
    nonce_buf = ctypes.create_string_buffer(nonce)
    key_buf = ctypes.create_string_buffer(key)
    if fn(out, ctypes.byref(out_len), None, cipher_buf, len(ciphertext), None, 0, nonce_buf, key_buf) != 0:
        raise ValueError("Wrong password or Vault authentication failed; data was not changed.")
    return out.raw[:out_len.value]


def connect(path: Path, create=False):
    if create:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(path.parent, 0o700)
    if not path.is_file():
        raise FileNotFoundError(f"Vault does not exist: {path}. Run 'server-tools vault init'.")
    os.chmod(path, 0o600)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA secure_delete=ON")
    return db


def prompt_password_feedback(prompt: str, checks):
    """Read a hidden password and redraw live validation checks below the prompt."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise RuntimeError("Vault password entry requires an interactive terminal.")
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    new = termios.tcgetattr(fd)
    new[3] &= ~(termios.ECHO | termios.ICANON)
    new[6][termios.VMIN] = 1
    new[6][termios.VTIME] = 0
    value = bytearray()
    use_color = "NO_COLOR" not in os.environ
    green = "\033[32m" if use_color else ""
    red = "\033[31m" if use_color else ""
    reset = "\033[0m" if use_color else ""

    def render():
        lines = []
        decoded = value.decode("utf-8", errors="ignore")
        for label, predicate in checks:
            ok = predicate(decoded)
            mark = f"{green}✓{reset}" if ok else f"{red}✗{reset}"
            lines.append(f"  {mark} {label}")
        # Redraw the checklist in place without echoing password characters.
        sys.stdout.write(f"\033[{len(lines)}A")
        for line in lines:
            sys.stdout.write("\r\033[2K" + line + "\n")
        sys.stdout.flush()

    sys.stdout.write(prompt + "\n")
    for label, _ in checks:
        sys.stdout.write(f"  ✗ {label}\n")
    sys.stdout.flush()
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, new)
        while True:
            char = os.read(fd, 1)
            if char in (b"\n", b"\r"):
                break
            if char in (b"\x7f", b"\x08"):
                if value:
                    value.pop()
                    while value and (value[-1] & 0xC0) == 0x80:
                        value.pop()
                render()
                continue
            if char == b"\x04":
                raise EOFError
            if char == b"\x03":
                raise KeyboardInterrupt
            if char >= b" ":
                value.extend(char)
                render()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write("\n")
        sys.stdout.flush()
    return value.decode("utf-8")


def create_vault(path: Path, password=None):
    """Create a Vault; callers may supply a confirmed password from a native UI."""
    if path.exists():
        raise FileExistsError(f"Vault already exists: {path}")
    lib = sodium_lib()
    if password is None:
        if not sys.stdin.isatty():
            raise RuntimeError("Vault initialization requires an interactive terminal.")
        while True:
            password = prompt_password_feedback(
                "Create Vault master password (input is hidden):",
                [("At least 12 characters", lambda value: len(value) >= 12)],
            )
            if len(password) < 12:
                print("[ERROR] Master password must contain at least 12 characters. Please try again.", file=sys.stderr)
                continue
            while True:
                confirm = prompt_password_feedback(
                    "Confirm master password (input is hidden):",
                    [
                        ("At least 12 characters", lambda value: len(value) >= 12),
                        ("Matches the first entry", lambda value: value == password),
                    ],
                )
                if confirm == password:
                    break
                print("[ERROR] Passwords do not match. Please confirm again.", file=sys.stderr)
            break
    elif len(password) < 12:
        raise ValueError("Master password must contain at least 12 characters.")
    salt, nonce = os.urandom(SALT_BYTES), os.urandom(NONCE_BYTES)
    key = derive(lib, password, salt)
    payload = json.dumps({"secrets": {}, "config": {}, "created_at": int(time.time())}, separators=(",", ":")).encode()
    ciphertext = encrypt(lib, key, nonce, payload)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE vault (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, kdf TEXT NOT NULL, opslimit INTEGER NOT NULL, memlimit INTEGER NOT NULL, salt BLOB NOT NULL, nonce BLOB NOT NULL, ciphertext BLOB NOT NULL)")
        db.execute("INSERT INTO vault VALUES (1,?,?,?,?,?,?,?)", (FORMAT_VERSION, "argon2id13", OPSLIMIT, MEMLIMIT, salt, nonce, ciphertext))
        db.commit()
    finally:
        db.close()
    os.chmod(path, 0o600)
    print(f"Vault created: {path}")


def load_payload(path: Path, password: str):
    lib = sodium_lib()
    db = connect(path)
    try:
        row = db.execute("SELECT version,kdf,opslimit,memlimit,salt,nonce,ciphertext FROM vault WHERE id=1").fetchone()
    finally:
        db.close()
    if not row:
        raise ValueError("Vault database is empty or invalid.")
    version, kdf, ops, mem, salt, nonce, ciphertext = row
    if version != FORMAT_VERSION or kdf != "argon2id13":
        raise ValueError("Unsupported Vault format or KDF version.")
    if ops != OPSLIMIT or mem != MEMLIMIT:
        raise ValueError("Vault KDF parameters do not match this implementation.")
    key = derive(lib, password, salt)
    raw = decrypt(lib, key, nonce, ciphertext)
    payload = json.loads(raw.decode())
    if not isinstance(payload.get("secrets"), dict) or not isinstance(payload.get("config"), dict):
        raise ValueError("Vault payload structure is invalid.")
    return lib, key, payload


def save_payload(path: Path, lib, key: bytes, payload):
    db = connect(path)
    try:
        row = db.execute("SELECT salt FROM vault WHERE id=1").fetchone()
        if not row:
            raise ValueError("Vault metadata missing")
        nonce = os.urandom(NONCE_BYTES)
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        ciphertext = encrypt(lib, key, nonce, raw)
        db.execute("UPDATE vault SET nonce=?, ciphertext=? WHERE id=1", (nonce, ciphertext))
        db.commit()
    finally:
        db.close()
    os.chmod(path, 0o600)


def unlock_once(path: Path):
    password = getpass.getpass("Vault password: ")
    return load_payload(path, password)


def list_values(payload):
    for group in ("secrets", "config"):
        for name in sorted(payload[group]):
            print(f"{group[:-1]:6} {name}")


def session(path: Path, timeout: int):
    if not sys.stdin.isatty():
        raise RuntimeError("Vault sessions require an interactive terminal.")
    with vault_lock(path):
        return _session_locked(path, timeout)


def _session_locked(path: Path, timeout: int):
    lib, key, payload = unlock_once(path)
    print(f"Vault unlocked. Auto-lock after {timeout} seconds of inactivity. Type 'help' for commands.")
    last = time.monotonic()
    try:
        while True:
            remaining = max(0.0, timeout - (time.monotonic() - last))
            if remaining <= 0:
                print("\nVault automatically locked after inactivity.")
                break
            print("vault> ", end="", flush=True)
            ready, _, _ = select.select([sys.stdin], [], [], remaining)
            if not ready:
                print("\nVault automatically locked after inactivity.")
                break
            line = sys.stdin.readline()
            if not line:
                break
            command = line.strip().split()
            if not command:
                continue
            last = time.monotonic()
            op = command[0].lower()
            if op in ("exit", "quit", "lock"):
                break
            if op == "help":
                print("list | set NAME | set-config NAME | get NAME | delete NAME | export FILE.vault | lock")
            elif op == "list":
                list_values(payload)
            elif op in ("set", "set-config") and len(command) == 2:
                name = command[1]
                value = session_getpass(f"Enter value for {name}: ", max(1.0, timeout - (time.monotonic() - last)))
                payload["secrets" if op == "set" else "config"][name] = value
                save_payload(path, lib, key, payload)
                print("Saved encrypted value.")
            elif op == "get" and len(command) == 2:
                name = command[1]
                if name in payload["secrets"]: print(payload["secrets"][name])
                elif name in payload["config"]: print(payload["config"][name])
                else: print("Key not found.", file=sys.stderr)
            elif op == "delete" and len(command) == 2:
                name = command[1]
                if name not in payload["secrets"] and name not in payload["config"]:
                    print("Key not found.")
                    continue
                answer = input(f"Delete Vault entry '{name}' permanently? [y/N] ").strip().lower()
                if answer not in ("y", "yes"):
                    print("Cancelled.")
                    continue
                payload["secrets"].pop(name, None)
                payload["config"].pop(name, None)
                save_payload(path, lib, key, payload)
                print("Deleted.")
            elif op == "export" and len(command) == 2:
                dest = Path(command[1]).expanduser()
                if dest.suffix != ".vault": raise ValueError("Encrypted snapshot filename must end in .vault")
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists(): raise FileExistsError(f"Destination already exists: {dest}")
                shutil.copy2(path, dest); os.chmod(dest, 0o600)
                print(f"Encrypted snapshot exported: {dest}")
            else:
                print("Unknown command or invalid arguments. Type 'help'.", file=sys.stderr)
    finally:
        # Best-effort zeroing of a mutable copy; Python may retain immutable copies until GC.
        mutable = bytearray(key)
        for i in range(len(mutable)): mutable[i] = 0
        payload.clear()


def one_shot(args):
    with vault_lock(DEFAULT_DB):
        return _one_shot_locked(args)


def _one_shot_locked(args):
    if args.action == "import":
        src = Path(args.path).expanduser()
        if not src.is_file():
            raise FileNotFoundError(src)
        password = getpass.getpass("Snapshot master password: ")
        _, import_key, import_payload = load_payload(src, password)  # Authenticate before replacing local state.
        import_payload.clear()
        import_key_buffer = bytearray(import_key)
        for i in range(len(import_key_buffer)): import_key_buffer[i] = 0
        password = ""
        if not sys.stdin.isatty():
            raise RuntimeError("Import requires interactive confirmation.")
        if input(f"Replace local Vault with verified snapshot {src}? [y/N] ").lower() not in ("y", "yes"):
            print("Cancelled.")
            return
        DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(DEFAULT_DB.parent, 0o700)
        fd, tmp = tempfile.mkstemp(prefix="vault-import-", dir=DEFAULT_DB.parent)
        os.close(fd)
        try:
            shutil.copyfile(src, tmp)
            os.chmod(tmp, 0o600)
            os.replace(tmp, DEFAULT_DB)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        print("Vault snapshot imported and authenticated.")
        return
    lib, key, payload = unlock_once(DEFAULT_DB)
    try:
        if args.action == "get":
            name = args.name
            if name in payload["secrets"]: print(payload["secrets"][name])
            elif name in payload["config"]: print(payload["config"][name])
            else: raise KeyError(f"Vault key not found: {name}")
        elif args.action == "list": list_values(payload)
        elif args.action == "set":
            value = getpass.getpass(f"Enter secret value for {args.name}: ")
            payload["secrets"][args.name] = value; save_payload(DEFAULT_DB, lib, key, payload)
        elif args.action == "set-config":
            value = getpass.getpass(f"Enter config value for {args.name}: ")
            payload["config"][args.name] = value; save_payload(DEFAULT_DB, lib, key, payload)
        elif args.action == "delete":
            if args.name not in payload["secrets"] and args.name not in payload["config"]:
                raise KeyError(f"Vault key not found: {args.name}")
            if not sys.stdin.isatty():
                raise RuntimeError("Vault deletion requires interactive confirmation.")
            answer = input(f"Delete Vault entry '{args.name}' permanently? [y/N] ").strip().lower()
            if answer not in ("y", "yes"):
                print("Cancelled.")
                return
            payload["secrets"].pop(args.name, None)
            payload["config"].pop(args.name, None)
            save_payload(DEFAULT_DB, lib, key, payload)
            print("Deleted.")
        elif args.action == "export":
            dest = Path(args.path).expanduser()
            if dest.suffix != ".vault": raise ValueError("Encrypted snapshot filename must end in .vault")
            if dest.exists(): raise FileExistsError(f"Destination already exists: {dest}")
            dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(DEFAULT_DB, dest); os.chmod(dest, 0o600)
            print(f"Encrypted snapshot exported: {dest}")
    finally:
        payload.clear()


def main():
    p = argparse.ArgumentParser(description="Linux Server Toolkit encrypted Vault")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    s = sub.add_parser("session"); s.add_argument("--timeout", type=int, default=300)
    for action in ("get", "set", "set-config", "delete"):
        q = sub.add_parser(action); q.add_argument("name")
    sub.add_parser("list")
    for action in ("export", "import"):
        q = sub.add_parser(action); q.add_argument("path")
    args = p.parse_args()
    try:
        if args.cmd == "init":
            with vault_lock(DEFAULT_DB):
                create_vault(DEFAULT_DB)
        elif args.cmd == "session":
            if args.timeout < 60: raise ValueError("Session timeout must be at least 60 seconds.")
            session(DEFAULT_DB, args.timeout)
        else: args.action = args.cmd; one_shot(args)
    except (OSError, EOFError, ValueError, RuntimeError, KeyError, sqlite3.Error) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
