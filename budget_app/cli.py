"""명령어 정의와 대화형 입력, 사용자에게 보여 줄 실행 결과."""

import argparse
from itertools import islice
from pathlib import Path
from typing import Any

from .display import print_summary, print_transactions
from .models import BudgetError, check_date, check_month, check_name, parse_tags, positive
from .service import BudgetService
from .storage import Repository, locked


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.add_argument("--data-dir", type=Path, default=argparse.SUPPRESS,
                          help="장부 폴더 (기본 ./data)")

    def add_argument(self, *names: str, **kwargs: Any) -> argparse.Action:
        # 본문의 -limit과 실행 예시의 --limit을 모두 허용한다.
        aliases = [name[1:] for name in names if name.startswith("--")]
        return super().add_argument(*names, *aliases, **kwargs)

    def error(self, message: str) -> None:
        raise BudgetError(message, f"{self.prog} --help로 사용법을 확인하세요.")


def period(parser: Parser) -> None:
    parser.add_argument("--from", dest="start", type=check_date, default=None, help="시작일 YYYY-MM-DD")
    parser.add_argument("--to", dest="end", type=check_date, default=None, help="종료일 YYYY-MM-DD")


def month_option(parser: Parser, required: bool = True) -> None:
    parser.add_argument("--month", required=required, type=check_month, help="대상 월 YYYY-MM")


def entry_options(parser: Parser, *, required: bool) -> None:
    parser.add_argument("--type", choices=("income", "expense"), required=required, help="거래 유형")
    parser.add_argument("--category", type=check_name, required=required, help="등록된 카테고리")
    parser.add_argument("--amount", type=positive, required=required, help="금액(원)")
    parser.add_argument("--memo", help="메모")
    parser.add_argument("--tags", type=parse_tags, help="쉼표로 구분한 태그")


def build_parser() -> Parser:
    root = Parser(prog="python -m budget_app", description="용돈 기입장 | 거래를 기록하고 월별 예산을 확인합니다.")
    commands = root.add_subparsers(dest="command", required=True, metavar="명령")
    commands.add_parser("add", help="대화형 거래 추가", description="날짜, 유형, 카테고리, 금액, 메모, 태그 순으로 입력합니다.")
    listing = commands.add_parser("list", help="거래일이 최신인 순서로 조회")
    listing.add_argument("--limit", type=positive, default=10, help="표시 건수 (기본 10)")
    search = commands.add_parser("search", help="여러 조건으로 거래 검색")
    period(search)
    search.add_argument("--category", type=check_name, help="카테고리명")
    search.add_argument("--type", choices=("income", "expense"), help="거래 유형")
    search.add_argument("--q", default="", help="메모에 포함된 단어")
    search.add_argument("--tag", default="", help="일치하는 태그")
    update = commands.add_parser("update", help="ID로 지정한 항목만 수정")
    update.add_argument("--id", required=True, help="거래 ID")
    update.add_argument("--date", type=check_date, help="변경할 날짜 YYYY-MM-DD")
    entry_options(update, required=False)
    delete = commands.add_parser("delete", help="거래 삭제")
    delete.add_argument("--id", required=True, help="거래 ID")

    summary = commands.add_parser("summary", help="월별 수입과 지출, 예산 사용률")
    month_option(summary)
    summary.add_argument("--top", type=positive, default=3, help="지출 상위 카테고리 수 (기본 3)")
    budget = commands.add_parser("budget", help="월 예산 설정 및 조회")
    budgets = budget.add_subparsers(dest="action", required=True)
    setting = budgets.add_parser("set", help="예산 등록 또는 변경")
    month_option(setting)
    setting.add_argument("--amount", type=positive, required=True, help="월 예산(원)")
    month_option(budgets.add_parser("show", help="예산 조회"))

    category = commands.add_parser("category", help="카테고리 관리")
    categories = category.add_subparsers(dest="action", required=True)
    categories.add_parser("list", help="등록된 이름 확인")
    for action, title in (("add", "추가"), ("remove", "삭제")):
        parser = categories.add_parser(action, help=title)
        parser.add_argument("--name", type=check_name, help="카테고리명 (생략 시 대화형)")

    load = commands.add_parser("import", help="CSV 파일 가져오기")
    load.add_argument("--from", dest="source", type=Path, required=True, help="UTF-8 CSV 파일")
    export = commands.add_parser("export", help="CSV 내보내기", description="--month 또는 --from과 --to를 함께 지정하세요.")
    export.add_argument("--out", type=Path, required=True, help="저장할 CSV 경로 (기존 파일 교체)")
    month_option(export, required=False)
    period(export)

    commands.add_parser("backup", help="현재 장부를 날짜와 시각이 포함된 ZIP으로 백업")
    recurring = commands.add_parser("recurring", help="매달 반복되는 거래 관리")
    rules = recurring.add_subparsers(dest="action", required=True)
    rule = rules.add_parser("add", help="반복 규칙 추가")
    rule.add_argument("--day", type=positive, required=True, help="매월 날짜 1~31, 짧은 달은 말일")
    entry_options(rule, required=True)
    rules.add_parser("list", help="규칙 목록")
    month_option(rules.add_parser("run", help="해당 월의 반복 거래 생성"))
    remove = rules.add_parser("remove", help="반복 규칙 삭제")
    remove.add_argument("--id", required=True, help="규칙 ID")
    return root


def prompt_add(service: BudgetService) -> None:
    date = check_date(input("날짜 (YYYY-MM-DD): ").strip())
    kind = input("유형 (income/expense): ").strip()
    if kind not in ("income", "expense"):
        raise BudgetError("잘못된 유형입니다.", "income 또는 expense를 입력하세요.")
    print("등록된 카테고리  " + ", ".join(service.repo.categories()))
    category = check_name(input("카테고리: "))
    service.require_category(category)
    amount = positive(input("금액 (원): ").strip())
    memo = input("메모 (선택): ")
    tags = parse_tags(input("태그 (쉼표로 구분, 선택): "))
    tx_id = service.add(date, kind, category, amount, memo, tags)
    print(f"[저장 완료] id={tx_id}")


def manage_rules(service: BudgetService, args: argparse.Namespace) -> None:
    if args.action == "add":
        rule_id = service.add_rule(args.day, args.type, args.category, args.amount, args.memo or "", args.tags or ())
        print(f"[반복 규칙 저장] id={rule_id}")
    elif args.action == "remove":
        service.remove_rule(args.id)
        print(f"[반복 규칙 삭제] id={args.id}")
    elif args.action == "run":
        print(f"[{args.month}] 반복 거래 {service.run_rules(args.month)}건 생성")
    else:
        rules = list(service.repo.rules())
        if not rules:
            print("등록된 반복 규칙이 없습니다.")
        for rule in rules:
            print(f"{rule.id}  매월 {rule.day}일  {rule.type}  {rule.category}  {rule.amount:,}원  {rule.memo!r}")


def execute(service: BudgetService, args: argparse.Namespace) -> None:
    repo = service.repo
    match args.command:
        case "add":
            prompt_add(service)
        case "list":
            print_transactions(islice(repo.transactions(), args.limit))
        case "search":
            print_transactions(service.search(
                start=args.start or "", end=args.end or "", category=args.category or "",
                kind=args.type or "", query=args.q, tag=args.tag,
            ))
        case "update":
            fields = ("date", "type", "category", "amount", "memo", "tags")
            changes = {key: getattr(args, key) for key in fields if getattr(args, key) is not None}
            service.update(args.id, changes)
            print(f"[수정 완료] id={args.id}")
        case "delete":
            service.delete(args.id)
            print(f"[삭제 완료] id={args.id}")
        case "summary":
            print_summary(args.month, service.summary(args.month), args.top)
        case "budget":
            if args.action == "set":
                service.set_budget(args.month, args.amount)
                print(f"[저장 완료] {args.month} 예산 {args.amount:,}원")
            else:
                budget = repo.budgets().get(args.month)
                print(f"{args.month} 예산 {budget:,}원" if budget else f"{args.month} 예산 미설정")
        case "category":
            if args.action == "list":
                for name in repo.categories():
                    print(f"- {name}")
            else:
                name = args.name or check_name(input("카테고리명: "))
                service.change_category(name, remove=args.action == "remove")
                result = "추가" if args.action == "add" else "삭제"
                print(f"[{result} 완료] category={name}")
        case "import":
            count = service.import_file(args.source)
            print(f"[가져오기 완료] {count}건 (imported={count}, skipped=0)")
        case "export":
            count = service.export_file(args.out, args.month or "", args.start or "", args.end or "")
            print(f"[내보내기 완료] {args.out} ({count}건)")
        case "backup":
            print(f"[백업 완료] {repo.backup()}")
        case "recurring":
            manage_rules(service, args)


def run(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    directory = getattr(args, "data_dir", Path("data"))
    with locked(directory):
        execute(BudgetService(Repository(directory)), args)
