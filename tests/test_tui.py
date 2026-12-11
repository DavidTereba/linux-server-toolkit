import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

if importlib.util.find_spec("textual") is None:
    raise unittest.SkipTest("The optional Textual dependency is not installed in this Python environment.")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules"))
import tui


class TextualApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def test_arrow_keys_and_enter_navigate_without_mouse(self):
        old_backup_root = tui.BACKUP_ROOT
        old_vault_path = tui.vault_backend.DEFAULT_DB
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tui.BACKUP_ROOT = Path(tmp) / "backups"
                tui.BACKUP_ROOT.mkdir()
                tui.vault_backend.DEFAULT_DB = Path(tmp) / "vault.sqlite3"

                app = tui.LinuxServerToolkit()
                async with app.run_test(size=(100, 32)) as pilot:
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "DashboardScreen")
                    self.assertEqual(app.screen.focused.id, "nav-backups")

                    await pilot.press("right")
                    self.assertEqual(app.screen.focused.id, "nav-vault")
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "VaultScreen")

                    await pilot.press("escape")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "DashboardScreen")
                    app.screen.query_one("#nav-backups").focus()
                    await pilot.pause()

                    await pilot.press("down")
                    self.assertEqual(app.screen.focused.id, "nav-system")
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "OperationsScreen")
                    self.assertEqual(app.screen.focused.id, "task-0")
        finally:
            tui.BACKUP_ROOT = old_backup_root
            tui.vault_backend.DEFAULT_DB = old_vault_path

    async def test_dashboard_navigation_and_vault_screen_mount(self):
        old_backup_root = tui.BACKUP_ROOT
        old_vault_path = tui.vault_backend.DEFAULT_DB
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tui.BACKUP_ROOT = Path(tmp) / "backups"
                tui.BACKUP_ROOT.mkdir()
                tui.vault_backend.DEFAULT_DB = Path(tmp) / "vault.sqlite3"

                app = tui.LinuxServerToolkit()
                async with app.run_test(size=(100, 32)) as pilot:
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "DashboardScreen")
                    self.assertIsNotNone(app.screen.query_one("#metric-memory"))

                    await pilot.click("#nav-vault")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "VaultScreen")
                    self.assertIn("Locked", str(app.screen.query_one("#vault-status").render()))

                    await pilot.click("#back")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "DashboardScreen")

                    await pilot.click("#nav-backups")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "BackupScreen")
                    self.assertIsNotNone(app.screen.query_one("#backup-table"))
        finally:
            tui.BACKUP_ROOT = old_backup_root
            tui.vault_backend.DEFAULT_DB = old_vault_path


if __name__ == "__main__":
    unittest.main()
