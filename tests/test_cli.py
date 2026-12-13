"""새 프로세스에서 매번 같은 장부를 열어 저장 결과까지 확인한다."""

import csv
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["date", "type", "category", "amount", "memo", "tags"]


class BudgetCLI(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.data = self.folder / "내 장부"

    def cli(self, *args: str, stdin: str = "", error: bool = False) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "budget_app", "--data-dir", str(self.data), *args],
            cwd=ROOT,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            input=stdin,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        output = result.stdout + result.stderr
        self.assertNotIn("Traceback", output)
        if error:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertTrue(output.strip())
        else:
            self.assertEqual(result.returncode, 0, output)
        return output

    def add(
        self,
        day: str,
        amount: int,
        category: str = "food",
        kind: str = "expense",
        memo: str = "",
        tags: str = "",
    ) -> str:
        inputs = [day, kind, category, str(amount), memo, tags]
        output = self.cli("add", stdin="\n".join(inputs) + "\n")
        ids = re.findall(r"id\s*=\s*(TX-\d+)", output)
        self.assertEqual(len(ids), 1, output)
        return ids[0]

    def ids(self, *args: str) -> list[str]:
        return re.findall(r"\bTX-\d+\b", self.cli(*args))

    def test_latest_by_date_then_id_and_combined_search(self) -> None:
        first = self.add("2024-03-02", 5000, memo="점심 식사", tags="외식,친구")
        older = self.add("2024-02-29", 800, memo="점심 식사", tags="외식")
        second = self.add("2024-03-02", 3000, memo="점심 간식", tags="간식")
        last = self.add("2024-03-04", 7000, "salary", "income")
        self.assertEqual(len({first, older, second, last}), 4)
        self.assertEqual(self.ids("list", "--limit", "2"), [last, second])
        self.assertEqual(self.ids("search", "--q", "점심"), [second, first, older])
        self.assertEqual(self.ids("search", "--tag", "친구"), [first])
        self.assertEqual(self.ids("search", "--type", "income"), [last])
        self.assertEqual(self.ids("search", "--category", "food"), [second, first, older])
        matches = self.ids(
            "search", "--from", "2024-03-02", "--to", "2024-03-02",
            "--category", "food", "--type", "expense", "--q", "점심", "--tag", "외식",
        )
        self.assertEqual(matches, [first])

    def test_update_reorders_and_delete_protects_other_entries(self) -> None:
        target = self.add("2024-01-01", 5000, memo="변경 전", tags="고정")
        other = self.add("2024-01-03", 3000)
        self.cli(
            "update", "--id", target, "--date", "2024-01-05", "--amount", "25000",
            "--category", "salary", "--type", "income", "--memo", "변경 후", "--tags", "용돈,월급",
        )
        self.assertEqual(self.ids("list"), [target, other])
        updated = self.cli("search", "--tag", "월급", "--q", "변경 후")
        for value in (target, "2024-01-05", "25000", "salary", "income"):
            self.assertIn(value, updated.replace(",", ""))
        self.assertEqual(self.ids("search", "--tag", "고정"), [])
        self.cli("update", "--id", target, "--amount", "0", error=True)
        self.assertIn("25000", self.cli("list").replace(",", ""))
        self.cli("delete", "--id", target)
        self.cli("delete", "--id", target, error=True)
        self.cli("update", "--id", target, "--amount", "1", error=True)
        self.assertEqual(self.ids("list"), [other])

    def test_reject_invalid_data_without_changing_ledger(self) -> None:
        kept = self.add("2024-02-28", 4000)
        for index, value in [(0, "2023-02-29"), (1, "refund"), (2, "unknown"), (3, "0"), (3, "-5")]:
            with self.subTest(value=value):
                fields = ["2024-02-29", "expense", "food", "15000", "", ""]
                fields[index] = value
                self.cli("add", stdin="\n".join(fields) + "\n", error=True)
        self.cli("search", "--from", "2024-04-01", "--to", "2024-02-01", error=True)
        self.cli("list", "--limit", "0", error=True)
        self.assertEqual(self.ids("list"), [kept])

    def test_category_cannot_be_removed_while_used(self) -> None:
        self.cli("category", "add", stdin="교재비\n")
        self.assertIn("교재비", self.cli("category", "list"))
        entry = self.add("2024-02-29", 14000, "교재비")
        self.cli("category", "remove", "--name", "교재비", error=True)
        self.assertIn("교재비", self.cli("category", "list"))
        self.cli("delete", "--id", entry)
        self.cli("category", "remove", "--name", "교재비")
        self.assertNotIn("교재비", self.cli("category", "list"))

    def test_summary_budget_top_and_month_boundary(self) -> None:
        self.add("2024-02-01", 80000, "salary", "income")
        self.add("2024-02-17", 12000)
        self.add("2024-02-29", 9000)
        self.add("2024-02-26", 6000, "transport")
        self.add("2024-03-01", 70000, "rent")
        self.cli("budget", "set", "--month", "2024-02", "--amount", "18000")
        report = self.cli("summary", "--month", "2024-02", "--top", "1").replace(",", "")
        for value in ("80000", "27000", "53000", "food", "21000", "18000", "초과"):
            self.assertIn(value, report)
        self.assertRegex(report, r"150(?:\.0+)?\s*%")
        self.assertNotIn("transport", report)
        self.assertNotIn("rent", report)
        self.assertRegex(self.cli("summary", "--month", "2024-01"), r"없|0건")
        self.cli("summary", "--month", "2024-13", error=True)

    def test_csv_round_trip_and_date_filters(self) -> None:
        self.add("2024-05-31", 3400, memo='책, "토지"', tags="도서,선물")
        self.add("2024-06-01", 2100)
        target = self.folder / "오월 거래.csv"
        self.cli("export", "--out", str(target), "--month", "2024-05")
        with target.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows[0], FIELDS)
        self.assertEqual(rows[1:], [["2024-05-31", "expense", "food", "3400", '책, "토지"', "도서,선물"]])
        june = self.folder / "june.csv"
        self.cli("export", "--out", str(june), "--from", "2024-06-01", "--to", "2024-06-01")
        self.assertIn("2100", june.read_text(encoding="utf-8"))
        self.assertNotIn("3400", june.read_text(encoding="utf-8"))
        self.data = self.folder / "새 장부"
        self.cli("import", "--from", str(target))
        self.assertEqual(len(self.ids("search", "--tag", "선물", "--q", "토지")), 1)
        self.cli("export", "--out", str(self.folder / "all.csv"), error=True)

    def test_bad_csv_row_does_not_import_earlier_rows(self) -> None:
        kept = self.add("2024-01-01", 2000)
        source = self.folder / "bad.csv"
        with source.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(FIELDS)
            writer.writerow(["2024-01-02", "expense", "food", "1100", "첫 행", ""])
            writer.writerow(["2024-01-03", "expense", "food", "-5", "잘못된 행", ""])
        self.cli("import", "--from", str(source), error=True)
        self.assertEqual(self.ids("list"), [kept])


if __name__ == "__main__":
    unittest.main()
