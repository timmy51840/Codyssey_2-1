"""한글 폭을 고려한 콘솔 표와 월별 보고서."""

from collections.abc import Iterable
from unicodedata import combining, east_asian_width

from .models import Summary, Transaction

_HEADERS = ("ID", "날짜", "유형", "카테고리", "금액(원)", "메모", "태그")
_WIDTHS = (10, 10, 7, 10, 12, 10, 8)  # 열 사이의 두 칸까지 총 79칸


def _safe(text: str) -> str:
    """메모 안의 줄바꿈, 탭, 터미널 제어 문자 등을 눈에 보이는 문자로 바꾼다."""
    return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in text)


def _width(text: str) -> int:
    return sum(
        2 if east_asian_width(ch) in ("W", "F") else 1
        for ch in text if not combining(ch)
    )


def _print_row(values: tuple[str, ...]) -> None:
    cells = []
    details = []
    for label, width, value in zip(_HEADERS, _WIDTHS, values, strict=True):
        text = _safe(value)
        if _width(text) > width:
            details.append(f"    {label}  {text}")
            text = "..."
        padding = " " * (width - _width(text))
        cells.append(padding + text if label == "금액(원)" else text + padding)
    print("  ".join(cells).rstrip())
    for detail in details:
        print(detail)


def print_transactions(rows: Iterable[Transaction]) -> None:
    """열 너비를 미리 정해 두어 첫 거래부터 즉시 출력한다."""
    empty = True
    for row in rows:
        if empty:
            _print_row(_HEADERS)
            print("  ".join("-" * width for width in _WIDTHS))
            empty = False
        _print_row((
            row.id, row.date, row.type, row.category, f"{row.amount:,}",
            row.memo, ",".join(row.tags),
        ))
    if empty:
        print("표시할 거래가 없습니다.")


def print_summary(month: str, report: Summary, top: int) -> None:
    print(f"[{month} 월별 요약]")
    if not report.income and not report.expense:
        print("데이터 없음")
    print(f"총수입  {report.income:>15,}원")
    print(f"총지출  {report.expense:>15,}원")
    print(f"잔액    {report.income - report.expense:>15,}원")

    if report.budget is not None:
        usage = 100 * report.expense / report.budget
        print(f"예산    {report.budget:>15,}원  (사용률 {usage:.1f}%)")
        remaining = report.budget - report.expense
        if remaining < 0:
            print(f"[초과 경고] 예산을 {-remaining:,}원 초과했습니다.")
        else:
            print(f"남은 예산 {remaining:,}원")

    if report.by_category:
        print(f"\n카테고리별 지출 TOP {top}")
        ranked = sorted(report.by_category.items(), key=lambda item: (-item[1], item[0]))
        for rank, (name, amount) in enumerate(ranked[:top], start=1):
            label = f"{rank}) {_safe(name)}"
            gap = " " * max(2, 18 - _width(label))
            print(f"{label}{gap}{amount:>12,}원")
