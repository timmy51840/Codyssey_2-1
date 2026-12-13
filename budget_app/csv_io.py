"""UTF-8 CSV 교환 형식. 가져오는 순서에 따라 새 거래 번호를 부여한다."""

import csv
from collections.abc import Iterable, Iterator
from pathlib import Path

from .models import BudgetError, Transaction, parse_tags, positive
from .storage import atomic_writer

COLUMNS = ("date", "type", "category", "amount", "memo", "tags")


def read_csv(path: Path, start: int, categories: set[str]) -> Iterator[Transaction]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        fields = reader.fieldnames or []
        if (not set(COLUMNS[:4]).issubset(fields) or set(fields) - set(COLUMNS)
                or len(set(fields)) != len(fields)):
            raise BudgetError("CSV 헤더가 잘못되었습니다.", "첫 줄을 " + ",".join(COLUMNS) + "로 맞추세요.")
        for number, row in enumerate(reader, start):
            try:
                if None in row or any(row[key] is None for key in COLUMNS[:4]):
                    raise BudgetError("열 개수가 맞지 않습니다.", "쉼표가 있는 값은 큰따옴표로 묶으세요.")
                category = row["category"].strip()
                if category not in categories:
                    raise BudgetError("등록되지 않은 카테고리입니다.", "category add로 먼저 등록하세요.")
                yield Transaction(
                    f"TX-{number:06d}", row["date"].strip(), row["type"].strip(), category,
                    positive(row["amount"].strip()), row.get("memo") or "", parse_tags(row.get("tags") or ""),
                )
            except BudgetError as exc:
                raise BudgetError(f"CSV {reader.line_num}행 오류. {exc}", exc.hint) from exc


def write_csv(path: Path, rows: Iterable[Transaction]) -> int:
    if path.suffix.lower() != ".csv":
        raise BudgetError("출력 파일의 확장자를 확인하세요.", "--out에 .csv로 끝나는 경로를 지정하세요.")
    count = 0
    with atomic_writer(path) as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for tx in rows:
            writer.writerow((tx.date, tx.type, tx.category, tx.amount, tx.memo, ",".join(tx.tags)))
            count += 1
    return count
