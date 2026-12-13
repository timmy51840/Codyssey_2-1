"""거래, 반복 규칙, 월 집계와 입력 검증."""

import re
from dataclasses import dataclass
from datetime import date as calendar_date


class BudgetError(Exception):
    """사용자가 바로 고칠 수 있는 오류와 안내."""

    def __init__(self, reason: str, hint: str) -> None:
        super().__init__(reason)
        self.hint = hint


def check_date(value: str) -> str:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            calendar_date.fromisoformat(value)
            return value
        except ValueError:
            pass
    raise BudgetError("올바른 날짜가 아닙니다.", "실제 날짜를 YYYY-MM-DD로 입력하세요. 예) 2026-01-15")


def check_month(value: str) -> str:
    try:
        check_date(f"{value}-01")
    except BudgetError:
        raise BudgetError("올바른 월이 아닙니다.", "YYYY-MM으로 입력하세요. 예) 2026-01") from None
    return value


def positive(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,15}", value) or int(value) == 0:
        raise BudgetError("0보다 큰 정수가 필요합니다.", "쉼표와 부호 없이 1~15자리 숫자를 입력하세요.")
    return int(value)


def check_amount(value: int) -> int:
    if type(value) is not int or not 0 < value < 10**15:
        raise BudgetError("금액이 잘못되었습니다.", "15자리 이내의 양의 정수로 입력하세요.")
    return value


def check_name(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise BudgetError("카테고리명이 올바르지 않습니다.", "한 줄로 비어 있지 않은 이름을 입력하세요.")
    return value.strip()


def parse_tags(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(part.strip() for part in text.split(",") if part.strip()))


def check_entry(kind: str, category: str, amount: int, memo: str, tags: tuple[str, ...]) -> None:
    if kind not in ("income", "expense"):
        raise BudgetError("거래 유형을 확인하세요.", "수입은 income, 지출은 expense를 사용하세요.")
    if check_name(category) != category:
        raise BudgetError("카테고리명에 앞뒤 공백이 있습니다.", "공백을 제거하세요.")
    check_amount(amount)
    if not isinstance(memo, str):
        raise BudgetError("메모 형식 오류입니다.", "메모는 문자열을 사용하세요.")
    if not isinstance(tags, tuple) or any(
        not isinstance(t, str) or not t or not t.isprintable() or "," in t or t != t.strip() for t in tags
    ):
        raise BudgetError("태그 형식 오류입니다.", "태그 이름을 쉼표로 구분해 입력하세요.")


@dataclass(frozen=True)
class Transaction:
    id: str
    date: str
    type: str
    category: str
    amount: int
    memo: str = ""
    tags: tuple[str, ...] = ()
    occurrence: str = ""

    def __post_init__(self) -> None:
        if not re.fullmatch(r"TX-[0-9]+", self.id):
            raise BudgetError("거래 ID 형식 오류입니다.", "list로 거래 ID를 확인하세요.")
        check_date(self.date)
        check_entry(self.type, self.category, self.amount, self.memo, self.tags)
        if not isinstance(self.occurrence, str):
            raise BudgetError("반복 내역 표시 오류입니다.", "반복 규칙과 월을 확인하세요.")

    @property
    def order(self) -> tuple[str, int]:
        return self.date, int(self.id[3:])


@dataclass(frozen=True)
class Rule:
    id: str
    day: int
    type: str
    category: str
    amount: int
    memo: str = ""
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not re.fullmatch(r"R-[a-f0-9]{12}", self.id):
            raise BudgetError("반복 ID 형식 오류입니다.", "recurring list로 규칙을 확인하세요.")
        if type(self.day) is not int or not 1 <= self.day <= 31:
            raise BudgetError("반복일 범위를 벗어났습니다.", "--day에 1~31을 입력하세요.")
        check_entry(self.type, self.category, self.amount, self.memo, self.tags)


@dataclass(frozen=True)
class Summary:
    income: int
    expense: int
    by_category: dict[str, int]
    budget: int | None
