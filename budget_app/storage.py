"""한 줄씩 읽는 JSONL 저장소와 파일 보호 장치."""

import json
import os
import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO, TypeVar
from zipfile import ZIP_DEFLATED, ZipFile

from .models import BudgetError, Rule, Transaction, check_amount, check_month, check_name

T = TypeVar("T")
Record = dict[str, Any]
DEFAULT_CATEGORIES = ("food", "transport", "rent", "salary", "etc")


@contextmanager
def locked(directory: Path) -> Iterator[None]:
    """동일 장부를 동시에 바꾸지 않도록 실행 중에만 OS 잠금을 유지한다."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".budget.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise BudgetError("장부를 잠글 수 없습니다.", "다른 실행을 끝내고 다시 시도하세요.") from exc
        yield  # 파일이 닫히면 운영체제가 잠금을 해제한다.


@contextmanager
def atomic_writer(path: Path) -> Iterator[TextIO]:
    """같은 폴더에 완성본을 만든 후 한 번에 교체한다."""
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", newline="", dir=path.parent, delete=False, suffix=".tmp"
    ) as temp:
        pending = Path(temp.name)
        try:
            yield temp
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            os.replace(pending, path)
        finally:
            temp.close()
            pending.unlink(missing_ok=True)


def read_rows(path: Path, decode: Callable[[Record], T]) -> Iterator[T]:
    with path.open(encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                if not isinstance(data, dict):
                    raise ValueError("JSON 객체가 필요합니다.")
                yield decode(data)
            except (BudgetError, KeyError, ValueError, TypeError) as exc:
                raise BudgetError(
                    f"{path.name} {line_no}행을 읽을 수 없습니다. {exc}",
                    "해당 줄의 형식을 확인하거나 백업에서 복원하세요.",
                ) from exc


def write_rows(path: Path, rows: Iterable[Record]) -> None:
    with atomic_writer(path) as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def entry_fields(row: Record) -> Record:
    tags = row.get("tags", [])
    if not isinstance(tags, list):
        raise ValueError("tags는 배열이어야 합니다.")
    return {**row, "tags": tuple(tags)}


def read_transactions(path: Path) -> Iterator[Transaction]:
    return read_rows(path, lambda row: Transaction(**entry_fields(row)))


def budget_pair(row: Record) -> tuple[str, int]:
    return check_month(row["month"]), check_amount(row["amount"])


class Repository:
    """거래는 제너레이터로 제공하고, 작은 설정은 필요할 때만 읽는다."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.transactions_file = directory / "transactions.jsonl"
        self.categories_file = directory / "categories.jsonl"
        self.budgets_file = directory / "budgets.jsonl"
        self.rules_file = directory / "recurring.jsonl"
        self.counter_file = directory / "sequence.jsonl"
        self.files = (
            self.transactions_file, self.categories_file, self.budgets_file,
            self.rules_file, self.counter_file,
        )
        for path in self.files:
            if not path.exists():
                path.touch(exist_ok=False)
        if not self.categories():
            self.save_categories(DEFAULT_CATEGORIES)

    def transactions(self) -> Iterator[Transaction]:
        previous = None
        for tx in read_transactions(self.transactions_file):
            if previous is not None and tx.order >= previous:
                raise BudgetError("거래 정렬 순서 또는 ID가 잘못되었습니다.", "같은 시점의 백업 파일 전체를 복원하세요.")
            previous = tx.order
            yield tx

    def save_transactions(self, rows: Iterable[Transaction]) -> None:
        write_rows(self.transactions_file, (asdict(row) for row in rows))

    def categories(self) -> list[str]:
        return list(read_rows(self.categories_file, lambda row: check_name(row["name"])))

    def save_categories(self, names: Iterable[str]) -> None:
        write_rows(self.categories_file, ({"name": name} for name in names))

    def budgets(self) -> dict[str, int]:
        return dict(read_rows(self.budgets_file, budget_pair))

    def save_budgets(self, budgets: dict[str, int]) -> None:
        write_rows(self.budgets_file, ({"month": m, "amount": a} for m, a in sorted(budgets.items())))

    def rules(self) -> Iterator[Rule]:
        return read_rows(self.rules_file, lambda row: Rule(**entry_fields(row)))

    def save_rules(self, rules: Iterable[Rule]) -> None:
        write_rows(self.rules_file, (asdict(rule) for rule in rules))

    def last_number(self) -> int:
        numbers = list(read_rows(self.counter_file, lambda row: row["last_id"]))
        if len(numbers) > 1 or (numbers and (type(numbers[0]) is not int or numbers[0] < 0)):
            raise BudgetError("거래 번호 파일이 손상되었습니다.", "sequence.jsonl을 백업에서 복원하세요.")
        # 이전 시점의 번호 파일이 섞여도 현재 장부에 있는 ID를 다시 쓰지 않는다.
        largest = max((tx.order[1] for tx in self.transactions()), default=0)
        return max(largest, numbers[0] if numbers else 0)

    def reserve(self, number: int) -> None:
        # 거래 쓰기에 실패해도 번호가 건너뛸 뿐, 이미 쓴 번호가 재발급되지는 않는다.
        write_rows(self.counter_file, [{"last_id": number}])

    def backup(self) -> Path:
        folder = self.directory / "backups"
        folder.mkdir(exist_ok=True)
        target = folder / f"budget-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
        with tempfile.TemporaryDirectory(dir=folder) as work:
            pending = Path(work) / target.name
            with ZipFile(pending, "w", compression=ZIP_DEFLATED) as archive:
                for path in self.files:
                    archive.write(path, arcname=path.name)
            os.replace(pending, target)
        return target
