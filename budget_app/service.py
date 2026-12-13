"""거래와 예산에 대한 규칙. 콘솔 입출력은 CLI가 담당한다."""

import calendar
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from .csv_io import read_csv, write_csv
from .models import BudgetError, Rule, Summary, Transaction, check_amount, check_date, check_month, check_name
from .ordering import newest, ordered_batch
from .storage import Repository


class BudgetService:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def require_category(self, name: str) -> None:
        if name not in self.repo.categories():
            raise BudgetError("등록되지 않은 카테고리입니다.", "category list로 확인하거나 category add로 등록하세요.")

    def change_category(self, name: str, *, remove: bool) -> None:
        name = check_name(name)
        categories = self.repo.categories()
        if remove:
            self.require_category(name)
            if len(categories) == 1:
                raise BudgetError("마지막 카테고리입니다.", "새 카테고리를 먼저 추가하세요.")
            if any(tx.category == name for tx in self.repo.transactions()):
                raise BudgetError("거래에서 사용 중입니다.", "search --category로 확인한 뒤 거래를 수정하세요.")
            if any(rule.category == name for rule in self.repo.rules()):
                raise BudgetError("반복 규칙에서 사용 중입니다.", "recurring list로 규칙을 확인하세요.")
            categories.remove(name)
        else:
            if name in categories:
                raise BudgetError("이미 등록된 카테고리입니다.", "category list로 등록된 이름을 확인하세요.")
            categories.append(name)
        self.repo.save_categories(categories)

    def _insert(self, rows: Iterable[Transaction]) -> int:
        """신규 내역만 정렬한 다음 기존 파일과 한 줄씩 합친다."""
        count = 0
        highest = 0

        def pending() -> Iterator[Transaction]:
            nonlocal count, highest
            for tx in rows:
                count += 1
                highest = max(highest, tx.order[1])
                yield tx

        def combined() -> Iterator[Transaction]:
            batch = ordered_batch(pending(), self.repo.directory)
            yield from newest(batch, self.repo.transactions())
            if count:
                self.repo.reserve(highest)

        self.repo.save_transactions(combined())
        return count

    def add(self, date: str, kind: str, category: str, amount: int, memo: str, tags: tuple[str, ...]) -> str:
        self.require_category(category)
        tx_id = f"TX-{self.repo.last_number() + 1:06d}"
        self._insert([Transaction(tx_id, date, kind, category, amount, memo, tags)])
        return tx_id

    def find(self, tx_id: str) -> Transaction:
        found = None
        for tx in self.repo.transactions():
            if tx.id == tx_id:
                if found is not None:
                    raise BudgetError("같은 ID가 두 번 등장합니다.", "백업에서 장부를 복원한 뒤 다시 시도하세요.")
                found = tx
        if found is None:
            raise BudgetError("해당 ID의 거래가 없습니다.", "list 또는 search로 ID를 확인하세요.")
        return found

    def update(self, tx_id: str, changes: dict[str, Any]) -> None:
        if not changes or not changes.keys() <= {"date", "type", "category", "amount", "memo", "tags"}:
            raise BudgetError("수정 항목이 필요합니다.", "update --help에서 지원하는 옵션을 확인하세요.")
        changed = replace(self.find(tx_id), **changes)
        self.require_category(changed.category)
        others = (tx for tx in self.repo.transactions() if tx.id != tx_id)
        self.repo.save_transactions(newest(others, [changed]))

    def delete(self, tx_id: str) -> None:
        self.find(tx_id)
        self.repo.save_transactions(tx for tx in self.repo.transactions() if tx.id != tx_id)

    def search(
        self, *, start: str = "", end: str = "", category: str = "",
        kind: str = "", query: str = "", tag: str = "", month: str = "",
    ) -> Iterator[Transaction]:
        if start:
            check_date(start)
        if end:
            check_date(end)
        if month:
            check_month(month)
        if start and end and start > end:
            raise BudgetError("시작일이 종료일보다 늦습니다.", "--from과 --to 순서를 확인하세요.")
        if category:
            self.require_category(category)
        for tx in self.repo.transactions():
            if (start and tx.date < start) or (month and tx.date[:7] < month):
                continue
            if (end and tx.date > end) or (month and tx.date[:7] != month):
                continue
            if (category and tx.category != category) or (kind and tx.type != kind):
                continue
            if query.casefold() not in tx.memo.casefold() or (tag and tag not in tx.tags):
                continue
            yield tx

    def summary(self, month: str) -> Summary:
        income = 0
        expenses: Counter[str] = Counter()
        for tx in self.search(month=month):
            if tx.type == "income":
                income += tx.amount
            else:
                expenses[tx.category] += tx.amount
        return Summary(income, sum(expenses.values()), dict(expenses), self.repo.budgets().get(month))

    def set_budget(self, month: str, amount: int) -> None:
        budgets = self.repo.budgets()
        budgets[check_month(month)] = check_amount(amount)
        self.repo.save_budgets(budgets)

    def import_file(self, path: Path) -> int:
        start = self.repo.last_number() + 1
        return self._insert(read_csv(path, start, set(self.repo.categories())))

    def export_file(self, path: Path, month: str, start: str, end: str) -> int:
        if (month and (start or end)) or (not month and not (start and end)):
            raise BudgetError("내보낼 기간을 확인하세요.", "--month 하나 또는 --from과 --to를 함께 지정하세요.")
        return write_csv(path, self.search(start=start, end=end, month=month))

    def add_rule(
        self, day: int, kind: str, category: str, amount: int, memo: str, tags: tuple[str, ...]
    ) -> str:
        self.require_category(category)
        rule = Rule(f"R-{uuid4().hex[:12]}", day, kind, category, amount, memo, tags)
        self.repo.save_rules([*self.repo.rules(), rule])
        return rule.id

    def remove_rule(self, rule_id: str) -> None:
        rules = {r.id: r for r in self.repo.rules()}
        if rule_id not in rules:
            raise BudgetError("해당 반복 규칙이 없습니다.", "recurring list로 ID를 확인하세요.")
        del rules[rule_id]
        self.repo.save_rules(rules.values())

    def run_rules(self, month: str) -> int:
        year, number = map(int, check_month(month).split("-"))
        last_day = calendar.monthrange(year, number)[1]
        rules = {f"{r.id}/{month}": r for r in self.repo.rules()}
        for tx in self.repo.transactions():
            rules.pop(tx.occurrence, None)
        if not rules:
            return 0

        start = self.repo.last_number() + 1
        generated = []
        for index, (key, rule) in enumerate(rules.items(), start):
            self.require_category(rule.category)
            date = f"{month}-{min(rule.day, last_day):02d}"
            generated.append(Transaction(
                f"TX-{index:06d}", date, rule.type, rule.category, rule.amount,
                rule.memo, rule.tags, occurrence=key,
            ))
        return self._insert(generated)
