"""고장 상황과 복원, 스트리밍, 반복 내역을 임시 장부에서 검증한다."""

import io
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from budget_app.cli import run
from budget_app.models import BudgetError
from budget_app.service import BudgetService
from budget_app.storage import Repository, locked


class SafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.repo = Repository(self.folder)
        self.service = BudgetService(self.repo)

    def record(self) -> str:
        return self.service.add("2024-02-29", "expense", "food", 3200, "간식", ("과자",))

    def test_id_not_reused_after_deletion_or_stale_counter(self) -> None:
        before = self.record()
        self.service.delete(before)
        current = self.record()
        self.repo.reserve(0)
        later = self.record()
        self.assertEqual(len({before, current, later}), 3)

    def test_duplicate_id_cannot_delete_two_transactions(self) -> None:
        tx_id = self.record()
        path = self.repo.transactions_file
        first = path.read_text(encoding="utf-8")
        path.write_text(first + first.replace("02-29", "02-28"), encoding="utf-8")
        original = path.read_bytes()
        with self.assertRaisesRegex(BudgetError, "같은 ID"):
            self.service.delete(tx_id)
        self.assertEqual(path.read_bytes(), original)

    def test_interrupted_replace_does_not_damage_data(self) -> None:
        tx_id = self.record()
        original = self.repo.transactions_file.read_bytes()
        with patch("budget_app.storage.os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.service.update(tx_id, {"amount": 100})
            with self.assertRaises(PermissionError):
                self.service.delete(tx_id)
        self.assertEqual(self.repo.transactions_file.read_bytes(), original)
        self.assertFalse(list(self.folder.glob("*.tmp")))

    def test_limit_reads_only_prefix_but_mutation_checks_corrupt_tail(self) -> None:
        tx_id = self.record()
        with self.repo.transactions_file.open("a", encoding="utf-8") as stream:
            stream.write("broken json\n")
        original = self.repo.transactions_file.read_bytes()
        output = io.StringIO()
        with redirect_stdout(output):
            run(["list", "-limit", "1", "--data-dir", str(self.folder)])
        self.assertIn(tx_id, output.getvalue())
        with self.assertRaisesRegex(BudgetError, "2행"):
            self.service.delete(tx_id)
        self.assertEqual(self.repo.transactions_file.read_bytes(), original)

    def test_restorable_archive(self) -> None:
        tx_id = self.record()
        self.service.set_budget("2024-02", 3000)
        archive = self.repo.backup()
        self.assertRegex(archive.name, r"budget-\d{8}-\d{6}-\d{6}\.zip")
        restored = self.folder / "복구"
        with ZipFile(archive) as backup:
            self.assertIsNone(backup.testzip())
            self.assertEqual(set(backup.namelist()), {p.name for p in self.repo.files})
            backup.extractall(restored)
        service = BudgetService(Repository(restored))
        self.assertEqual(service.summary("2024-02").budget, 3000)
        self.assertEqual(service.find(tx_id).memo, "간식")

    def test_recurring_month_end_repeat_protection_and_category(self) -> None:
        rule = self.service.add_rule(31, "expense", "rent", 300000, "월세", ("고정",))
        with self.assertRaises(BudgetError):
            self.service.change_category("rent", remove=True)
        self.assertEqual(self.service.run_rules("2024-02"), 1)
        self.assertEqual(self.service.run_rules("2024-02"), 0)
        tx = next(self.repo.transactions())
        self.assertEqual(tx.date, "2024-02-29")
        self.service.update(tx.id, {"date": "2024-03-01"})
        self.assertEqual(self.service.run_rules("2024-02"), 0)
        self.assertEqual(self.service.run_rules("2025-02"), 1)
        self.assertEqual(next(self.repo.transactions()).date, "2025-02-28")
        self.service.remove_rule(rule)
        self.assertEqual(self.service.run_rules("2025-03"), 0)
        self.assertEqual(len(list(self.repo.transactions())), 2)

    def test_csv_batch_merge_and_rollback_across_chunks(self) -> None:
        self.record()
        source = self.folder / "batch.csv"
        content = "date,type,category,amount\n" + "".join(
            f"2024-02-{day % 29 + 1:02d},expense,transport,{day + 1}\n" for day in range(47)
        )
        with patch("budget_app.ordering.CHUNK_SIZE", 5):
            source.write_text(content, encoding="utf-8-sig")
            self.assertEqual(self.service.import_file(source), 47)
            keys = [row.order for row in self.repo.transactions()]
            self.assertEqual(len(set(keys)), 48)
            self.assertEqual(keys, sorted(keys, reverse=True))
            original = [path.read_bytes() for path in self.repo.files]
            source.write_text(content + "2024-01-04,expense,food,0\n", encoding="utf-8")
            with self.assertRaisesRegex(BudgetError, "49행"):
                self.service.import_file(source)
            self.assertEqual([path.read_bytes() for path in self.repo.files], original)

    def test_another_process_cannot_write_during_command(self) -> None:
        with locked(self.folder):
            result = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "budget_app", "category", "add",
                 "--name", "overlap", "--data-dir", str(self.folder)],
                capture_output=True, encoding="utf-8", timeout=10,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("잠글", result.stderr)
        self.assertNotIn("overlap", self.repo.categories())

    def test_help_available_without_initializing_storage(self) -> None:
        commands = [
            "", "add", "list", "update", "delete", "search", "summary", "export", "import", "backup",
            "budget", "budget set", "budget show", "category", "category add", "category remove",
            "category list", "recurring", "recurring add", "recurring list", "recurring run", "recurring remove",
        ]
        dest = self.folder / "uncreated"
        for command in commands:
            with self.subTest(command=command), redirect_stdout(io.StringIO()) as output:
                with self.assertRaises(SystemExit) as result:
                    run(["--data-dir", str(dest), *command.split(), "--help"])
                self.assertEqual(result.exception.code, 0)
                self.assertIn("--help", output.getvalue())
        self.assertFalse(dest.exists())
