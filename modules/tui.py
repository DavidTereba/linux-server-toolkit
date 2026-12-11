#!/usr/bin/env python3
"""Native Textual administration UI for Linux Server Toolkit.

The UI owns navigation, forms, confirmations and task presentation. Existing
Bash modules remain the operational backend until they are migrated to Python.
Vault operations use the Vault module's Python API directly.
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    from textual import work
    from textual.app import App, ComposeResult
    from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
    from textual.screen import ModalScreen, Screen
    from textual.widgets import (
        Button, DataTable, Footer, Header, Input, Label, ProgressBar,
        RichLog, Static,
    )
except ImportError as exc:
    print(
        "The interactive UI dependency is missing.\n"
        "From the project checkout, install it with: sudo bash ./install-ui.sh",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc

MODULE_DIR = Path(__file__).resolve().parent
REPO_ROOT = MODULE_DIR.parent
CLI = os.environ.get("ST_CLI_PATH") or shutil.which("server-tools") or str(REPO_ROOT / "bin" / "server-tools")
BACKUP_ROOT = Path(os.environ.get("ST_BACKUP_ROOT", "/var/backups/server-tools"))
VAULT_IDLE_SECONDS = max(60, int(os.environ.get("ST_VAULT_IDLE_TIMEOUT_SECONDS", "300")))

spec = importlib.util.spec_from_file_location("server_tools_vault", MODULE_DIR / "vault.py")
vault_backend = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(vault_backend)


class ArrowNavigationMixin:
    """Give buttons spatial arrow-key navigation without stealing text/table keys."""

    def on_key(self, event) -> None:
        direction = event.key
        if direction not in ("up", "down", "left", "right"):
            return
        focused = self.focused
        # Inputs own cursor movement; tables and logs own row/scroll navigation.
        if isinstance(focused, (Input, DataTable, RichLog)):
            return

        focusable = list(self.focus_chain)
        if not focusable:
            return
        if focused not in focusable:
            self.focus_next()
            event.stop()
            return

        region = focused.region
        origin_x = region.x + region.width / 2
        origin_y = region.y + region.height / 2
        candidates = []
        for widget in focusable:
            if widget is focused:
                continue
            target = widget.region
            target_x = target.x + target.width / 2
            target_y = target.y + target.height / 2
            dx, dy = target_x - origin_x, target_y - origin_y
            if direction == "right" and dx <= 0:
                continue
            if direction == "left" and dx >= 0:
                continue
            if direction == "down" and dy <= 0:
                continue
            if direction == "up" and dy >= 0:
                continue
            primary = abs(dx) if direction in ("left", "right") else abs(dy)
            cross = abs(dy) if direction in ("left", "right") else abs(dx)
            candidates.append((primary + cross * 2.5, cross, widget))

        if candidates:
            self.set_focus(min(candidates, key=lambda item: (item[0], item[1]))[2])
        elif direction in ("down", "right"):
            self.focus_next()
        else:
            self.focus_previous()
        event.stop()


class PromptDialog(ArrowNavigationMixin, ModalScreen):
    AUTO_FOCUS = "#dialog-input"
    BINDINGS = [("escape", "cancel", "Cancel")]

    def action_cancel(self) -> None:
        self.dismiss(None)

    CSS = """
    PromptDialog { align: center middle; }
    #dialog { width: 70; max-width: 90%; height: auto; padding: 2 3; border: round $accent; background: $surface; }
    #prompt-title { text-style: bold; margin-bottom: 1; }
    #prompt-input { margin: 1 0; }
    #dialog-actions { height: auto; align-horizontal: right; }
    #dialog-actions Button { margin-left: 1; }
    """

    def __init__(self, title: str, prompt: str, password: bool = False, placeholder: str = ""):
        super().__init__()
        self.title_text = title
        self.prompt_text = prompt
        self.password = password
        self.placeholder = placeholder

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(self.title_text, id="prompt-title")
            yield Static(self.prompt_text)
            yield Input(placeholder=self.placeholder, password=self.password, id="dialog-input")
            with Horizontal(id="dialog-actions"):
                yield Button("Cancel", id="cancel")
                yield Button("Continue", variant="primary", id="continue")

    def on_mount(self) -> None:
        self.query_one("#dialog-input", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "continue":
            self.dismiss(self.query_one("#dialog-input", Input).value)
        else:
            self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)


class ConfirmDialog(ArrowNavigationMixin, ModalScreen):
    AUTO_FOCUS = "#no"
    BINDINGS = [("escape", "cancel", "Cancel")]

    def action_cancel(self) -> None:
        self.dismiss(False)

    CSS = """
    ConfirmDialog { align: center middle; }
    #confirm-box { width: 72; max-width: 90%; height: auto; padding: 2 3; border: round $warning; background: $surface; }
    #confirm-title { text-style: bold; margin-bottom: 1; }
    #confirm-actions { height: auto; align-horizontal: right; margin-top: 1; }
    #confirm-actions Button { margin-left: 1; }
    """

    def __init__(self, title: str, message: str):
        super().__init__()
        self.title_text = title
        self.message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-box"):
            yield Label(self.title_text, id="confirm-title")
            yield Static(self.message)
            with Horizontal(id="confirm-actions"):
                yield Button("Cancel", id="no")
                yield Button("Confirm", variant="warning", id="yes")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


class ValueDialog(ArrowNavigationMixin, ModalScreen):
    AUTO_FOCUS = "#close"
    BINDINGS = [("escape", "cancel", "Close")]

    def action_cancel(self) -> None:
        self.dismiss()

    CSS = """
    ValueDialog { align: center middle; }
    #value-box { width: 84; max-width: 95%; height: auto; max-height: 80%; padding: 2 3; border: round $accent; background: $surface; }
    #value-text { height: auto; max-height: 16; overflow-y: auto; border: solid $panel; padding: 1; }
    #value-actions { height: auto; align-horizontal: right; margin-top: 1; }
    """

    def __init__(self, title: str, value: str):
        super().__init__()
        self.title_text = title
        self.value = value

    def compose(self) -> ComposeResult:
        with Vertical(id="value-box"):
            yield Label(self.title_text)
            yield Static(self.value, id="value-text", markup=False)
            with Horizontal(id="value-actions"):
                yield Button("Close", variant="primary", id="close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()


class ToolScreen(ArrowNavigationMixin, Screen):
    AUTO_FOCUS = "Button"
    BINDINGS = [("escape", "back", "Back")]

    def compose_shell(self, title: str, subtitle: str = "") -> ComposeResult:
        yield Header()
        yield Static(title, classes="page-title")
        if subtitle:
            yield Static(subtitle, classes="page-subtitle")

    def action_back(self) -> None:
        if getattr(self, "_task_running", False):
            self.app.notify("This screen stays open until the current operation finishes.", severity="warning")
            return
        if getattr(self, "_vault_action_running", False):
            self.app.notify("Finish or cancel the current Vault dialog first.", severity="warning")
            return
        self.app.pop_screen()

    async def ask(self, title: str, prompt: str, password: bool = False, placeholder: str = "") -> Optional[str]:
        return await self.app.push_screen_wait(PromptDialog(title, prompt, password, placeholder))

    async def confirm(self, title: str, message: str) -> bool:
        return bool(await self.app.push_screen_wait(ConfirmDialog(title, message)))

    async def run_backend(self, args: list[str], title: str, confirmed: bool = False) -> None:
        """Run an existing safe backend module without exposing a shell prompt."""
        log = self.query_one("#task-log", RichLog)
        status = self.query_one("#task-status", Static)
        progress = self.query_one("#task-progress", ProgressBar)
        if getattr(self, "_task_running", False):
            self.app.notify("Another operation is already running on this screen.", severity="warning")
            return
        self._task_running = True
        for button in self.query(Button):
            button.disabled = True
        log.clear()
        progress.display = True
        status.update(f"{title} — starting…")
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        if confirmed:
            # This flag is only set after a native confirmation dialog in this UI.
            env["ST_UI_CONFIRMED"] = "1"
        try:
            process = await asyncio.create_subprocess_exec(
                CLI, *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=env,
            )
            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                log.write(line.decode("utf-8", errors="replace").rstrip())
            code = await process.wait()
            progress.display = False
            if code == 0:
                status.update(f"[green]Completed:[/green] {title}")
                self.app.notify(f"{title} completed.")
            else:
                status.update(f"[red]Failed:[/red] {title} (exit code {code})")
                log.write(f"Operation failed with exit code {code}.")
                self.app.notify(f"{title} failed (exit code {code}).", severity="error")
        except FileNotFoundError:
            progress.display = False
            status.update("[red]The server-tools executable was not found.[/red]")
        except Exception as exc:
            progress.display = False
            status.update(f"[red]Unable to run operation: {exc}[/red]")
        finally:
            self._task_running = False
            if self.is_mounted:
                for button in self.query(Button):
                    button.disabled = False


class DashboardScreen(ToolScreen):
    BINDINGS = [("ctrl+q", "quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("LINUX SERVER TOOLKIT", classes="hero-title")
        yield Static("Server administration workspace", classes="page-subtitle")
        with Grid(id="metrics-grid"):
            yield Static("CPU\n—", id="metric-cpu", classes="metric")
            yield Static("MEMORY\n—", id="metric-memory", classes="metric")
            yield Static("DISK\n—", id="metric-disk", classes="metric")
            yield Static("UPTIME\n—", id="metric-uptime", classes="metric")
        yield Static("Administration", classes="section-title")
        with Grid(id="navigation-grid"):
            yield Button("Backups", id="nav-backups", variant="primary")
            yield Button("Encrypted Vault", id="nav-vault")
            yield Button("System diagnostics", id="nav-system")
            yield Button("SSL certificates", id="nav-ssl")
            yield Button("Maintenance & updates", id="nav-maintenance")
            yield Button("Security scan", id="nav-security")
            yield Button("Mail / SpamAssassin", id="nav-spam")
            yield Button("Network speed test", id="nav-network")
            yield Button("Cloud Vault sync", id="nav-cloud")
            yield Button("Optional tools", id="nav-extra")
        yield Static("↑ ↓ ← → Navigate   Enter Open   Tab Next   Esc Back   Q Quit", classes="hint")
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_metrics()
        self.set_interval(5, self.refresh_metrics)

    def refresh_metrics(self) -> None:
        try:
            load = os.getloadavg()[0]
        except (AttributeError, OSError):
            load = 0.0
        cpu_count = os.cpu_count() or 1
        self.query_one("#metric-cpu", Static).update(f"LOAD\n{load:.2f} / {cpu_count}")
        try:
            mem = {}
            for line in Path("/proc/meminfo").read_text().splitlines():
                key, raw = line.split(":", 1)
                mem[key] = int(raw.strip().split()[0])
            total = mem["MemTotal"]
            used = total - mem.get("MemAvailable", mem.get("MemFree", 0))
            self.query_one("#metric-memory", Static).update(f"MEMORY\n{used / total * 100:.0f}% used")
        except (OSError, KeyError, ValueError):
            self.query_one("#metric-memory", Static).update("MEMORY\nUnavailable")
        disk = shutil.disk_usage("/")
        self.query_one("#metric-disk", Static).update(f"ROOT DISK\n{disk.used / disk.total * 100:.0f}% used")
        try:
            seconds = float(Path("/proc/uptime").read_text().split()[0])
            days = int(seconds // 86400)
            hours = int((seconds % 86400) // 3600)
            self.query_one("#metric-uptime", Static).update(f"UPTIME\n{days}d {hours}h")
        except (OSError, ValueError):
            self.query_one("#metric-uptime", Static).update("UPTIME\nUnavailable")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        routes = {
            "nav-backups": BackupScreen, "nav-vault": VaultScreen,
            "nav-system": lambda: OperationsScreen("System diagnostics"),
            "nav-ssl": lambda: OperationsScreen("SSL certificates"),
            "nav-maintenance": lambda: OperationsScreen("Maintenance & updates"),
            "nav-security": lambda: OperationsScreen("Security scan"),
            "nav-spam": lambda: OperationsScreen("Mail / SpamAssassin"),
            "nav-network": lambda: OperationsScreen("Network speed test"),
            "nav-cloud": lambda: OperationsScreen("Cloud Vault sync"),
            "nav-extra": lambda: OperationsScreen("Optional tools"),
        }
        factory = routes.get(event.button.id)
        if factory:
            self.app.push_screen(factory())


class BackupScreen(ToolScreen):
    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("BACKUP MANAGER", classes="page-title")
        yield Static(f"Backup repository: {BACKUP_ROOT}  |  Arrows: navigate  Enter: select  Tab: next  Esc: back", classes="page-subtitle")
        with Horizontal(id="backup-actions"):
            yield Button("Refresh", id="refresh")
            yield Button("Backup web", id="web", variant="primary")
            yield Button("Backup mail", id="mail")
            yield Button("Backup /etc", id="etc")
            yield Button("Backup MySQL", id="mysql")
        yield DataTable(id="backup-table", cursor_type="row")
        with Horizontal(id="backup-secondary"):
            yield Button("Backup a path…", id="path")
            yield Button("Verify selected", id="verify")
            yield Button("Preview cleanup", id="preview")
            yield Button("Delete old backups…", id="prune", variant="warning")
            yield Button("Back", id="back")
        yield Static("Idle", id="task-status", classes="task-status")
        yield ProgressBar(total=None, id="task-progress")
        yield RichLog(id="task-log", wrap=True, markup=False)
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#backup-table", DataTable)
        table.add_columns("Category", "Archive", "Size", "Modified")
        self.refresh_backups()

    def refresh_backups(self) -> None:
        table = self.query_one("#backup-table", DataTable)
        table.clear()
        self.files = []
        if not BACKUP_ROOT.is_dir():
            self.query_one("#task-status", Static).update("No backup directory has been created yet.")
            return
        for path in sorted(BACKUP_ROOT.rglob("*"), key=lambda item: item.stat().st_mtime if item.exists() else 0, reverse=True):
            if not path.is_file() or not path.name.endswith((".tar.gz", ".tgz", ".sql.gz")):
                continue
            stat = path.stat()
            self.files.append(path)
            category = path.parent.relative_to(BACKUP_ROOT).parts[0] if path.parent != BACKUP_ROOT else "files"
            size = f"{stat.st_size / 1024**2:.1f} MB"
            modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
            table.add_row(category, path.name, size, modified, key=str(path))
        self.query_one("#task-status", Static).update(f"{len(self.files)} backup archive(s) found.")

    @work(exclusive=False)
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        key = event.button.id
        if key == "back":
            self.app.pop_screen()
        elif key == "refresh":
            self.refresh_backups()
        elif key in ("web", "mail", "etc", "mysql"):
            await self.run_backend(["backup", key], f"Backup {key}")
            self.refresh_backups()
        elif key == "path":
            path = await self.ask("Backup selected path", "Absolute path to back up:")
            if path:
                await self.run_backend(["backup", "paths", path], "Custom path backup")
                self.refresh_backups()
        elif key == "verify":
            row = self.query_one("#backup-table", DataTable).cursor_row
            if row < 0 or row >= len(self.files):
                self.app.notify("Select a backup archive first.", severity="warning")
                return
            await self.run_backend(["backup", "verify", str(self.files[row])], "Backup verification")
        elif key in ("preview", "prune"):
            days_text = await self.ask("Backup retention", "Delete/preview archives older than how many days?", placeholder="30")
            if not days_text:
                return
            if not days_text.isdigit() or int(days_text) < 1:
                self.app.notify("Enter a positive number of days.", severity="error")
                return
            if key == "preview":
                await self.run_backend(["backup", "prune", days_text], "Retention preview")
            elif await self.confirm("Delete old backup files?", f"Permanently delete toolkit backup archives older than {days_text} days? This cannot be undone."):
                await self.run_backend(["backup", "prune", days_text, "--apply"], "Backup cleanup", confirmed=True)
                self.refresh_backups()


class VaultScreen(ToolScreen):
    def __init__(self):
        super().__init__()
        self.lock_context = None
        self.lib = None
        self.key = None
        self.payload = None
        self.entries = []
        self.last_activity = time.monotonic()
        self._last_prompt_value = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("ENCRYPTED VAULT", classes="page-title")
        yield Static("Secrets are decrypted only while unlocked. Arrows: navigate  Enter: select  Tab: next  Esc: back", classes="page-subtitle")
        yield Static("Locked", id="vault-status", classes="vault-status")
        yield DataTable(id="vault-table", cursor_type="row")
        with Grid(id="vault-actions"):
            yield Button("Unlock", id="unlock", variant="primary")
            yield Button("Initialize", id="initialize")
            yield Button("Add secret", id="add-secret")
            yield Button("Add config", id="add-config")
            yield Button("Edit", id="edit")
            yield Button("Reveal", id="reveal")
            yield Button("Delete", id="delete", variant="warning")
            yield Button("Export snapshot", id="export")
            yield Button("Import snapshot", id="import")
            yield Button("Lock Vault", id="lock")
            yield Button("Back", id="back")
        yield Static(f"Auto-lock after {VAULT_IDLE_SECONDS} seconds of inactivity.", classes="hint")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#vault-table", DataTable).add_columns("Type", "Name")
        self.refresh_state()
        self.set_interval(1, self.check_idle)

    def refresh_state(self) -> None:
        table = self.query_one("#vault-table", DataTable)
        table.clear()
        self.entries = []
        unlocked = self.payload is not None
        self.query_one("#vault-status", Static).update(
            "[green]Unlocked[/green] — secrets loaded in memory" if unlocked else "[yellow]Locked[/yellow]"
        )
        self.query_one("#unlock", Button).disabled = unlocked
        self.query_one("#initialize", Button).disabled = unlocked or vault_backend.DEFAULT_DB.exists()
        for button_id in ("add-secret", "add-config", "edit", "reveal", "delete", "export", "lock"):
            self.query_one("#" + button_id, Button).disabled = not unlocked
        self.query_one("#import", Button).disabled = unlocked
        if unlocked:
            for group, values in (("Secret", self.payload["secrets"]), ("Config", self.payload["config"])):
                for name in sorted(values):
                    self.entries.append((group, name))
                    table.add_row(group, name, key=f"{group}:{name}")

    def check_idle(self) -> None:
        if self.payload is None:
            return
        now = time.monotonic()
        active_screen = self.app.screen
        if isinstance(active_screen, PromptDialog):
            try:
                current_value = active_screen.query_one("#dialog-input", Input).value
                if current_value != self._last_prompt_value:
                    self._last_prompt_value = current_value
                    self.last_activity = now
            except Exception:
                pass
        if now - self.last_activity >= VAULT_IDLE_SECONDS:
            # Remove any modal first so a revealed secret cannot remain on screen after lock.
            if active_screen is not self:
                self.app.pop_screen()
            self.lock_vault()
            self.app.notify("Vault automatically locked after inactivity.", severity="warning")

    def on_key(self, event) -> None:
        self.last_activity = time.monotonic()

    def on_mouse_down(self, event) -> None:
        self.last_activity = time.monotonic()

    async def unlock_vault(self) -> None:
        if not vault_backend.DEFAULT_DB.is_file():
            self.app.notify("Vault does not exist. Initialize it first.", severity="warning")
            return
        password = await self.ask("Unlock Vault", "Enter the master password:", password=True)
        if password is None:
            return
        context = vault_backend.vault_lock(vault_backend.DEFAULT_DB)
        try:
            context.__enter__()
            lib, key, payload = await asyncio.to_thread(vault_backend.load_payload, vault_backend.DEFAULT_DB, password)
        except Exception as exc:
            try:
                context.__exit__(None, None, None)
            except Exception:
                pass
            self.app.notify(f"Unable to unlock Vault: {exc}", severity="error")
            return
        finally:
            password = ""
        self.lock_context = context
        self.lib, self.key, self.payload = lib, key, payload
        self.last_activity = time.monotonic()
        self.refresh_state()
        self.app.notify("Vault unlocked.")

    async def initialize_vault(self) -> None:
        if vault_backend.DEFAULT_DB.exists():
            self.app.notify("Vault already exists.", severity="warning")
            return
        first = await self.ask("Initialize Vault", "Create a master password (minimum 12 characters):", password=True)
        if first is None:
            return
        if len(first) < 12:
            self.app.notify("Master password must contain at least 12 characters.", severity="error")
            return
        second = await self.ask("Confirm master password", "Enter the same master password again:", password=True)
        if second is None:
            return
        if first != second:
            self.app.notify("The passwords do not match.", severity="error")
            return
        try:
            def create_locked():
                with vault_backend.vault_lock(vault_backend.DEFAULT_DB):
                    vault_backend.create_vault(vault_backend.DEFAULT_DB, first)
            await asyncio.to_thread(create_locked)
            self.app.notify("Vault initialized successfully.")
        except Exception as exc:
            self.app.notify(f"Could not initialize Vault: {exc}", severity="error")
        finally:
            first = ""
            second = ""
        self.refresh_state()

    def selected_entry(self):
        row = self.query_one("#vault-table", DataTable).cursor_row
        if row < 0 or row >= len(self.entries):
            return None
        return self.entries[row]

    async def add_value(self, group: str) -> None:
        name = await self.ask("New Vault entry", "Entry name (example: service.password):")
        if not name:
            return
        if name in self.payload["secrets"] or name in self.payload["config"]:
            self.app.notify("That entry name already exists.", severity="error")
            return
        value = await self.ask("Entry value", "Enter the value. It will be encrypted before saving:", password=True)
        if value is None:
            return
        target = "secrets" if group == "Secret" else "config"
        self.payload[target][name] = value
        try:
            await asyncio.to_thread(vault_backend.save_payload, vault_backend.DEFAULT_DB, self.lib, self.key, self.payload)
            self.app.notify("Encrypted entry saved.")
        except Exception as exc:
            self.payload[target].pop(name, None)
            self.app.notify(f"Could not save entry: {exc}", severity="error")
        self.last_activity = time.monotonic()
        self.refresh_state()

    async def edit_value(self) -> None:
        entry = self.selected_entry()
        if not entry:
            self.app.notify("Select an entry first.", severity="warning")
            return
        group, name = entry
        target = self.payload["secrets" if group == "Secret" else "config"]
        old_value = target[name]
        new_value = await self.ask("Edit Vault entry", f"Enter the new value for {name}:", password=True)
        if new_value is None:
            return
        target[name] = new_value
        try:
            await asyncio.to_thread(vault_backend.save_payload, vault_backend.DEFAULT_DB, self.lib, self.key, self.payload)
            self.app.notify("Vault entry updated.")
        except Exception as exc:
            target[name] = old_value
            self.app.notify(f"Could not update entry: {exc}", severity="error")
        self.last_activity = time.monotonic()
        self.refresh_state()

    async def import_snapshot(self) -> None:
        source_text = await self.ask("Import encrypted snapshot", "Absolute path to a .vault snapshot:")
        if not source_text:
            return
        source = Path(source_text).expanduser()
        if source.suffix != ".vault" or not source.is_file():
            self.app.notify("Choose an existing encrypted .vault file.", severity="error")
            return
        if source.resolve() == vault_backend.DEFAULT_DB.resolve():
            self.app.notify("The selected file is already the active Vault database.", severity="error")
            return
        password = await self.ask("Authenticate snapshot", "Enter the snapshot master password:", password=True)
        if password is None:
            return
        temp_path = None
        context = vault_backend.vault_lock(vault_backend.DEFAULT_DB)
        try:
            context.__enter__()
            vault_backend.DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(vault_backend.DEFAULT_DB.parent, 0o700)
            fd, temp_name = tempfile.mkstemp(prefix="vault-import-", dir=vault_backend.DEFAULT_DB.parent)
            os.close(fd)
            temp_path = Path(temp_name)
            shutil.copyfile(source, temp_path)
            os.chmod(temp_path, 0o600)
            imported_lib, imported_key, imported_payload = await asyncio.to_thread(
                vault_backend.load_payload, temp_path, password
            )
            imported_payload.clear()
            key_buffer = bytearray(imported_key)
            for index in range(len(key_buffer)):
                key_buffer[index] = 0
            del imported_lib, imported_key
            if not await self.confirm("Replace local Vault?", "The snapshot has been authenticated. Replace the current local Vault with this snapshot?"):
                return
            os.replace(temp_path, vault_backend.DEFAULT_DB)
            temp_path = None
            self.app.notify("Authenticated Vault snapshot imported.")
            self.refresh_state()
        except Exception as exc:
            self.app.notify(f"Snapshot import failed; the local Vault was not replaced: {exc}", severity="error")
        finally:
            password = ""
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            try:
                context.__exit__(None, None, None)
            except Exception:
                pass

    @work(exclusive=False)
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if getattr(self, "_vault_action_running", False):
            return
        self._vault_action_running = True
        for button in self.query(Button):
            button.disabled = True
        try:
            await self._handle_button_pressed(event)
        finally:
            self._vault_action_running = False
            self.last_activity = time.monotonic()
            self._last_prompt_value = None
            if self.is_mounted:
                self.refresh_state()

    async def _handle_button_pressed(self, event: Button.Pressed) -> None:
        self.last_activity = time.monotonic()
        key = event.button.id
        if key == "back":
            self.lock_vault()
            self.app.pop_screen()
        elif key == "unlock":
            await self.unlock_vault()
        elif key == "initialize":
            await self.initialize_vault()
        elif key == "add-secret" and self.payload is not None:
            await self.add_value("Secret")
        elif key == "add-config" and self.payload is not None:
            await self.add_value("Config")
        elif key == "edit" and self.payload is not None:
            await self.edit_value()
        elif key == "import" and self.payload is None:
            await self.import_snapshot()
        elif key == "reveal" and self.payload is not None:
            entry = self.selected_entry()
            if not entry:
                self.app.notify("Select an entry first.", severity="warning")
                return
            group, name = entry
            if not await self.confirm("Reveal Vault value", f"Show the value for {name}? Anyone who can see this terminal may read it."):
                return
            values = self.payload["secrets" if group == "Secret" else "config"]
            await self.app.push_screen_wait(ValueDialog(name, values[name]))
        elif key == "delete" and self.payload is not None:
            entry = self.selected_entry()
            if not entry:
                self.app.notify("Select an entry first.", severity="warning")
                return
            group, name = entry
            if await self.confirm("Delete Vault entry", f"Permanently delete {name}?"):
                target = self.payload["secrets" if group == "Secret" else "config"]
                old = target.pop(name)
                try:
                    await asyncio.to_thread(vault_backend.save_payload, vault_backend.DEFAULT_DB, self.lib, self.key, self.payload)
                    self.app.notify("Entry deleted.")
                except Exception as exc:
                    target[name] = old
                    self.app.notify(f"Could not delete entry: {exc}", severity="error")
                self.refresh_state()
        elif key == "export" and self.payload is not None:
            destination = await self.ask("Export encrypted snapshot", "Absolute destination ending in .vault:", placeholder="/root/server-vault-backup.vault")
            if not destination:
                return
            dest = Path(destination).expanduser()
            if dest.suffix != ".vault":
                self.app.notify("Snapshot filename must end in .vault.", severity="error")
                return
            if dest.exists():
                self.app.notify("Destination already exists. Choose a new filename.", severity="error")
                return
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(vault_backend.DEFAULT_DB, dest)
                os.chmod(dest, 0o600)
                self.app.notify(f"Encrypted snapshot exported to {dest}.")
            except Exception as exc:
                self.app.notify(f"Export failed: {exc}", severity="error")
        elif key == "lock":
            self.lock_vault()
            self.app.notify("Vault locked.")

    def lock_vault(self, refresh: bool = True) -> None:
        if self.payload is not None:
            self.payload.clear()
        if self.key is not None:
            mutable = bytearray(self.key)
            for index in range(len(mutable)):
                mutable[index] = 0
        if self.lock_context is not None:
            try:
                self.lock_context.__exit__(None, None, None)
            except Exception:
                pass
        self.lock_context = None
        self.lib = None
        self.key = None
        self.payload = None
        if refresh:
            self.refresh_state()

    def on_unmount(self) -> None:
        self.lock_vault(refresh=False)


class OperationsScreen(ToolScreen):
    ACTIONS = {
        "System diagnostics": [
            ("Run health check", ["doctor"], False),
            ("System information", ["system", "info"], False),
            ("Full diagnostics", ["system", "diagnostics"], False),
        ],
        "SSL certificates": [
            ("Certificate status", ["ssl", "status"], False),
            ("Renewal simulation", ["ssl", "renew", "--dry-run"], False),
            ("Renew certificates now", ["ssl", "renew", "--apply"], True),
        ],
        "Maintenance & updates": [
            ("Check available updates", ["maintenance", "updates"], False),
            ("Apply regular upgrades", ["maintenance", "upgrade", "--apply"], True),
        ],
        "Network speed test": [
            ("Run speed test", ["network", "speedtest"], False),
        ],
        "Security scan": [],
        "Mail / SpamAssassin": [],
        "Cloud Vault sync": [],
        "Optional tools": [
            ("List GNU Screen sessions", ["session", "list"], False),
            ("Run ISPConfig update", ["ispconfig", "update"], True),
        ],
    }

    def __init__(self, title: str):
        super().__init__()
        self.title_text = title

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self.title_text.upper(), classes="page-title")
        yield Static("↑ ↓ Navigate  Enter Select  Tab Next control  Esc Back", classes="page-subtitle")
        actions = self.ACTIONS.get(self.title_text, [])
        with VerticalScroll(id="operation-list"):
            for index, (label, _, confirm_needed) in enumerate(actions):
                yield Button(label, id=f"task-{index}", variant="warning" if confirm_needed else "primary")
            if self.title_text in ("Security scan", "Mail / SpamAssassin", "Cloud Vault sync", "SSL certificates"):
                config_label = "Request new certificate…" if self.title_text == "SSL certificates" else "Configure operation…"
                yield Button(config_label, id="configure", variant="primary")
        yield Static("Ready", id="task-status", classes="task-status")
        yield ProgressBar(total=None, id="task-progress")
        yield RichLog(id="task-log", wrap=True, markup=False)
        yield Button("Back", id="back")
        yield Footer()

    @work(exclusive=False)
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        key = event.button.id
        if key == "back":
            self.app.pop_screen()
            return
        if key.startswith("task-"):
            index = int(key.split("-", 1)[1])
            label, args, needs_confirmation = self.ACTIONS[self.title_text][index]
            if needs_confirmation:
                message = {
                    "ssl": "This contacts the live ACME service and may renew installed certificates.",
                    "maintenance": "This installs regular package upgrades on the server. No reboot is scheduled.",
                    "ispconfig": "This runs the configured ISPConfig server update script.",
                }.get(args[0], "This operation changes the server.")
                if not await self.confirm(f"Confirm: {label}", message):
                    return
            await self.run_backend(args, label, confirmed=needs_confirmation)
            return
        if key == "configure":
            if self.title_text == "SSL certificates":
                webroot = await self.ask("Request SSL certificate", "Existing absolute webroot directory:")
                if not webroot:
                    return
                if not webroot.startswith("/") or not Path(webroot).is_dir():
                    self.app.notify("Choose an existing absolute webroot directory.", severity="error")
                    return
                email = await self.ask("ACME contact email", "Email address for certificate expiry notices:")
                if not email:
                    return
                domains_text = await self.ask("Certificate domains", "Enter one or more domains separated by spaces or commas:")
                if not domains_text:
                    return
                domains = domains_text.replace(",", " ").split()
                args = ["ssl", "issue", "--webroot", webroot, "--email", email]
                for domain in domains:
                    args.extend(["--domain", domain])
                if await self.confirm("Request live SSL certificate?", f"Request a certificate for {', '.join(domains)} using {webroot}? This contacts the live ACME service."):
                    await self.run_backend(args, "Request SSL certificate", confirmed=True)
            elif self.title_text == "Security scan":
                target = await self.ask("Security scan", "Absolute path to scan:")
                if not target:
                    return
                if not target.startswith("/"):
                    self.app.notify("The scan path must be absolute.", severity="error")
                    return
                if await self.confirm("Start security scan?", f"Scan {target}? Files will not be moved or deleted."):
                    await self.run_backend(["security", "scan", target], "Security scan", confirmed=True)
            elif self.title_text == "Mail / SpamAssassin":
                root = await self.ask("SpamAssassin learning", "Mail storage root (blank for auto-detect):")
                if root is None:
                    return
                if await self.confirm("Start SpamAssassin learning?", "The tool will learn from existing Junk/Spam folders. Source messages will not be moved or deleted."):
                    args = ["spam", "learn"] + ([root] if root.strip() else [])
                    await self.run_backend(args, "SpamAssassin learning", confirmed=True)
            elif self.title_text == "Cloud Vault sync":
                snapshot = await self.ask("Vault snapshot", "Path to encrypted .vault snapshot:")
                if not snapshot:
                    return
                remote = await self.ask("rclone destination", "Configured remote:path:")
                if not remote:
                    return
                if not snapshot.endswith(".vault"):
                    self.app.notify("Only encrypted .vault snapshots may be uploaded.", severity="error")
                    return
                if await self.confirm("Upload encrypted snapshot?", f"Upload {snapshot} to {remote}? Only encrypted data is transferred."):
                    await self.run_backend(["cloud", "push-vault", snapshot, remote], "Cloud Vault sync", confirmed=True)


class LinuxServerToolkit(App):
    TITLE = "Linux Server Toolkit"
    SUB_TITLE = "Server administration"
    CSS = """
    Screen { background: $surface; }
    .hero-title { text-style: bold; color: $accent; text-align: center; margin: 1 0 0 0; }
    .page-title { text-style: bold; color: $accent; margin: 1 2 0 2; }
    .page-subtitle { color: $text-muted; margin: 0 2 1 2; }
    .section-title { text-style: bold; margin: 1 2; }
    #metrics-grid { grid-size: 4 1; grid-gutter: 1 2; height: 5; margin: 1 2 2 2; }
    .metric { border: round $primary; padding: 0 1; text-align: center; content-align: center middle; }
    #navigation-grid { grid-size: 2 1; grid-gutter: 1 2; height: auto; margin: 0 2; }
    #navigation-grid Button { width: 1fr; }
    .hint { color: $text-muted; margin: 1 2; }
    #backup-table, #vault-table { height: 1fr; margin: 1 2; }
    #backup-actions, #backup-secondary { height: auto; margin: 0 1; }
    #vault-actions { grid-size: 4 3; grid-gutter: 1 1; height: auto; margin: 0 1; }
    #backup-actions Button, #backup-secondary Button, #vault-actions Button { margin: 0 1; }
    .vault-status { margin: 0 2; padding: 1; border: round $primary; }
    #operation-list { height: auto; max-height: 12; margin: 1 2; }
    #operation-list Button { width: 1fr; margin: 0 0 1 0; }
    .task-status { margin: 1 2 0 2; }
    #task-progress { margin: 0 2; }
    #task-log { height: 1fr; min-height: 8; margin: 1 2; border: round $panel; }
    #dialog-input { width: 1fr; }
    Button:focus { border: heavy $accent; background: $boost; }
    Input:focus { border: heavy $accent; }
    DataTable:focus { border: heavy $accent; }
    """
    BINDINGS = [("q", "quit", "Quit")]

    def on_mount(self) -> None:
        self.push_screen(DashboardScreen())

    def action_quit(self) -> None:
        active = self.screen
        if getattr(active, "_task_running", False):
            self.notify("Wait for the current server operation to finish before quitting.", severity="warning")
            return
        if getattr(active, "_vault_action_running", False):
            self.notify("Finish or cancel the current Vault action before quitting.", severity="warning")
            return
        self.exit()


if __name__ == "__main__":
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Interactive UI requires a terminal. Run: server-tools ui", file=sys.stderr)
        raise SystemExit(2)
    LinuxServerToolkit().run()
