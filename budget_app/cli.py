"""명령행 인터페이스 (CLI).

이 모듈은 사용자와 주고받는 일만 한다.

- 명령/옵션 해석 (argparse)
- 대화형 입력 (add, category add/remove의 이름)
- 결과 출력

계산과 규칙은 services.py, 파일 입출력은 storage.py에 맡긴다.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TypeVar

from .decorators import handle_errors, log_execution, logger, print_error
from .errors import UsageError, ValidationError
from .models import (
    Transaction,
    TransactionInput,
    TransactionPatch,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_id,
    parse_memo,
    parse_month,
    parse_tags,
    parse_type,
)
from .services import BudgetService, CategoryService, MonthlySummary, SearchFilter, TransactionService
from .storage import BudgetStore, CategoryStore, TransactionRepository

PROG = "python -m budget_app"
DEFAULT_DATA_DIR = "data"
DEFAULT_LIMIT = 10
DEFAULT_TOP = 3

T = TypeVar("T")


# ---------------------------------------------------------------- 앱 조립


@dataclass(frozen=True, slots=True)
class App:
    """명령 함수가 쓰는 서비스 묶음."""

    data_dir: Path
    transactions: TransactionService
    categories: CategoryService
    budgets: BudgetService


def open_app(data_dir: Path) -> App:
    """저장소와 서비스를 만든다. 저장 파일이 없으면 만들고 안내한다."""
    repo = TransactionRepository(data_dir)
    category_store = CategoryStore(data_dir)
    budget_store = BudgetStore(data_dir)

    created = []
    if repo.ensure_exists():
        created.append(repo.FILE_NAME)
    category_existed = category_store.path.exists()
    seeded = category_store.ensure_initialized()
    if not category_existed:
        created.append(category_store.FILE_NAME)
    if budget_store.ensure_exists():
        created.append(budget_store.FILE_NAME)

    if created:
        notice(f"저장 파일을 만들었습니다: {data_dir}/ ({', '.join(created)})")
    if seeded:
        notice(
            f"카테고리가 비어 있어 기본 카테고리를 등록했습니다: {', '.join(category_store.names())}"
            " (category add/remove로 바꿀 수 있습니다)"
        )

    _attach_log_file(data_dir / "app.log")
    return App(
        data_dir=data_dir,
        transactions=TransactionService(repo, category_store),
        categories=CategoryService(category_store, repo),
        budgets=BudgetService(budget_store, repo),
    )


def _attach_log_file(path: Path) -> None:
    if any(isinstance(h, logging.FileHandler) for h in logger.handlers):
        return
    try:
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError:
        return  # 로그를 못 남겨도 가계부 기능은 계속 쓸 수 있게 한다
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


# ---------------------------------------------------------------- 입출력 도우미


def notice(message: str) -> None:
    print(f"[안내] {message}", file=sys.stderr)


def ask(prompt: str, parse: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            text = input(prompt)
        except EOFError:
            raise UsageError(
                "입력이 끝나서 저장하지 못했습니다.",
                "터미널에서 직접 실행해 값을 차례로 입력하세요.",
            ) from None
        try:
            return parse(text)
        except ValidationError as e:
            print_error(e.message, e.hint)


def won(amount: int) -> str:
    return f"{amount:,}원"


def format_tx(tx: Transaction) -> str:
    """TX-000012 | 2026-11-15 | expense | food | 15,000 | 점심 | #meal"""
    parts = [tx.id, tx.date, tx.type, tx.category, f"{tx.amount:,}", tx.memo, " ".join(f"#{t}" for t in tx.tags)]
    while not parts[-1]:  # 비어 있는 메모/태그는 끝에서부터 생략
        parts.pop()
    return " | ".join(parts)


def optional(value: str | None, parse: Callable[[str], T]) -> T | None:
    return None if value is None else parse(value)


# ---------------------------------------------------------------- 명령


@log_execution
def cmd_add(app: App, args: argparse.Namespace) -> int:
    categories = app.categories.names()

    def registered(text: str) -> str:
        name = parse_category_name(text)
        if name not in categories:
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"목록에서 고르거나, 새 카테고리라면 먼저 등록하세요: category add --name {name}",
            )
        return name

    item = TransactionInput(
        date=ask("날짜(YYYY-MM-DD): ", parse_date),
        type=ask("타입(income/expense): ", parse_type),
        category=ask(f"카테고리({', '.join(categories)}): ", registered),
        amount=ask("금액(양수): ", parse_amount),
        memo=ask("메모(선택): ", parse_memo),
        tags=ask("태그(쉼표로 구분, 없으면 엔터): ", parse_tags),
    )
    tx = app.transactions.add(item)
    print(f"[저장 완료] id={tx.id}")
    if tx.type == "expense":
        summary = app.budgets.summarize(tx.month, top=0)
        if summary.over_budget:
            print(
                f"[경고] {tx.month} 지출이 예산을 {won(summary.over_budget)} 초과했습니다 "
                f"(사용률 {summary.usage_rate:.1f}%)."
            )
    return 0


@log_execution
def cmd_list(app: App, args: argparse.Namespace) -> int:
    items = app.transactions.recent(args.limit)
    if not items:
        notice("저장된 거래가 없습니다. add로 거래를 추가하세요.")
        return 0
    for tx in items:
        print(format_tx(tx))
    return 0


@log_execution
def cmd_search(app: App, args: argparse.Namespace) -> int:
    condition = SearchFilter(
        date_from=optional(args.date_from, parse_date),
        date_to=optional(args.date_to, parse_date),
        category=optional(args.category, parse_category_name),
        type=optional(args.type, parse_type),
        keyword=args.q,
        tag=args.tag,
    )
    _check_range(condition.date_from, condition.date_to)
    items = app.transactions.search(condition, args.limit)
    print(f"[검색 결과] {len(items)}건 (최신순)")
    for tx in items:
        print(format_tx(tx))
    return 0


@log_execution
def cmd_summary(app: App, args: argparse.Namespace) -> int:
    summary = app.budgets.summarize(parse_month(args.month), args.top)
    print(f"[{summary.month} 월별 요약]")
    if summary.count == 0:
        print(f"데이터 없음: {summary.month}에 기록된 거래가 없습니다.")
    else:
        print(f"총 수입: {won(summary.income)}")
        print(f"총 지출: {won(summary.expense)}")
        print(f"잔액: {won(summary.balance)}")
    _print_budget(summary)
    if summary.count == 0:
        return 0
    print()
    print(f"지출 TOP {args.top}")
    if not summary.top_expenses:
        print("지출 내역 없음")
    for rank, (category, amount) in enumerate(summary.top_expenses, start=1):
        print(f"{rank}) {category} {won(amount)}")
    return 0


def _print_budget(summary: MonthlySummary) -> None:
    if summary.budget is None:
        print(f"예산: 설정 안 됨 (budget set --month {summary.month} --amount <금액>으로 설정)")
        return
    print(f"예산: {won(summary.budget)} (사용률 {summary.usage_rate:.1f}%)")
    if summary.over_budget:
        print(f"[경고] 예산을 {won(summary.over_budget)} 초과했습니다!")
    else:
        print(f"남은 예산: {won(summary.budget - summary.expense)}")


@log_execution
def cmd_budget_set(app: App, args: argparse.Namespace) -> int:
    month = parse_month(args.month)
    amount = parse_amount(args.amount)
    previous = app.budgets.set(month, amount)
    suffix = f" (이전 {won(previous.amount)})" if previous else ""
    print(f"[저장 완료] {month} 예산 {won(amount)}{suffix}")
    return 0


@log_execution
def cmd_budget_list(app: App, args: argparse.Namespace) -> int:
    budgets = app.budgets.list_budgets()
    if not budgets:
        notice("설정된 예산이 없습니다. budget set --month YYYY-MM --amount <금액>으로 설정하세요.")
    for budget in budgets:
        print(f"{budget.month} | {won(budget.amount)}")
    return 0


@log_execution
def cmd_category_add(app: App, args: argparse.Namespace) -> int:
    name = parse_category_name(args.name) if args.name is not None else ask("카테고리명: ", parse_category_name)
    app.categories.add(name)
    print(f"[저장 완료] category={name}")
    return 0


@log_execution
def cmd_category_list(app: App, args: argparse.Namespace) -> int:
    for name, count in app.categories.usage():
        print(f"- {name} (거래 {count}건)")
    return 0


@log_execution
def cmd_category_remove(app: App, args: argparse.Namespace) -> int:
    name = parse_category_name(args.name) if args.name is not None else ask("삭제할 카테고리명: ", parse_category_name)
    replace_with = optional(args.replace, parse_category_name)
    moved = app.categories.remove(name, replace_with)
    suffix = f" (거래 {moved}건을 {replace_with}(으)로 옮김)" if moved else ""
    print(f"[삭제 완료] category={name}{suffix}")
    return 0


@log_execution
def cmd_update(app: App, args: argparse.Namespace) -> int:
    patch = TransactionPatch(
        date=optional(args.date, parse_date),
        type=optional(args.type, parse_type),
        category=optional(args.category, parse_category_name),
        amount=optional(args.amount, parse_amount),
        memo=optional(args.memo, parse_memo),
        tags=optional(args.tags, parse_tags),
    )
    if patch.is_empty():
        raise UsageError(
            "바꿀 항목이 없습니다.",
            "--date, --type, --category, --amount, --memo, --tags 중 하나 이상을 함께 쓰세요.",
        )
    before, after = app.transactions.update(parse_id(args.id), patch)
    print(f"[수정 완료] {after.id}")
    print(f"  변경 전: {format_tx(before)}")
    print(f"  변경 후: {format_tx(after)}")
    return 0


@log_execution
def cmd_delete(app: App, args: argparse.Namespace) -> int:
    deleted = app.transactions.delete(parse_id(args.id))
    print(f"[삭제 완료] {format_tx(deleted)}")
    return 0


@log_execution
def cmd_import(app: App, args: argparse.Namespace) -> int:
    report = app.transactions.import_csv(Path(args.source), strict=args.strict)
    imported, skipped = len(report.imported), len(report.skipped)

    if report.rolled_back:
        _print_skipped(report.skipped)
        raise ValidationError(
            f"오류 행이 {skipped}개 있어 한 건도 가져오지 않았습니다 (--strict).",
            "위 행을 고친 뒤 다시 가져오세요. 올바른 행만 먼저 가져오려면 --strict 없이 실행하세요.",
        )
    if imported == 0 and skipped:
        _print_skipped(report.skipped)
        raise ValidationError(
            f"가져온 거래가 없습니다. 모든 행({skipped}개)에 오류가 있습니다.",
            "CSV 스키마(date,type,category,amount,memo,tags)와 값을 확인하세요.",
        )

    label = "완료" if skipped == 0 else "부분 완료"
    print(f"[{label}] imported={imported}, skipped={skipped}")
    if report.imported:
        print(f"  새 id: {report.imported[0].id} ~ {report.imported[-1].id}")
    if skipped:
        _print_skipped(report.skipped)
        print("[힌트] 건너뛴 행만 고쳐서 새 CSV로 다시 import하세요. (이미 가져온 행을 다시 넣으면 중복됩니다)")
    return 0


def _print_skipped(skipped: list[tuple[int, str]]) -> None:
    print("건너뛴 행:")
    for line_no, reason in skipped:
        print(f"  - {line_no}행: {reason}")


@log_execution
def cmd_export(app: App, args: argparse.Namespace) -> int:
    if args.month is None and args.date_from is None and args.date_to is None:
        raise UsageError(
            "내보낼 조건이 없습니다.",
            "--month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD 중 하나 이상을 지정하세요.",
        )
    condition = SearchFilter(
        month=optional(args.month, parse_month),
        date_from=optional(args.date_from, parse_date),
        date_to=optional(args.date_to, parse_date),
    )
    _check_range(condition.date_from, condition.date_to)
    out = Path(args.out)
    count = app.transactions.export_csv(out, condition)
    print(f"[완료] {out} ({count} records)")
    if count == 0:
        notice("조건에 맞는 거래가 없어 헤더만 저장했습니다.")
    return 0


def _check_range(date_from: str | None, date_to: str | None) -> None:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValidationError(
            f"--from({date_from})이 --to({date_to})보다 늦습니다.",
            "시작일을 종료일보다 같거나 이르게 지정하세요.",
        )


# ---------------------------------------------------------------- 명령/옵션 정의


class KoreanArgumentParser(argparse.ArgumentParser):
    """옵션 오류를 argparse 기본 출력 대신 [오류]/[힌트] 형식으로 바꾼다."""

    def error(self, message: str) -> NoReturn:
        raise UsageError(f"명령어 사용법이 올바르지 않습니다: {message}", f"{self.prog} --help로 사용법을 확인하세요.")


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"정수가 아닙니다: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"1 이상이어야 합니다: {value}")
    return value


Handler = Callable[[App, argparse.Namespace], int]


def build_parser() -> KoreanArgumentParser:
    common = KoreanArgumentParser(add_help=False)
    common.add_argument(
        "--data-dir",
        default=argparse.SUPPRESS,
        metavar="DIR",
        help=f"저장 폴더 (기본: ./{DEFAULT_DATA_DIR})",
    )

    parser = KoreanArgumentParser(
        prog=PROG,
        add_help=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="파일(JSONL)에 저장하는 콘솔 가계부",
        epilog=(
            "예시:\n"
            f"  {PROG} add\n"
            f"  {PROG} list --limit 5\n"
            f"  {PROG} search --from 2026-11-01 --to 2026-11-30 --type expense\n"
            f"  {PROG} summary --month 2026-11 --top 3\n"
            f"  {PROG} <명령> --help    명령별 사용법"
        ),
    )
    _add_help(parser)
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR, metavar="DIR", help=f"저장 폴더 (기본: ./{DEFAULT_DATA_DIR})")
    commands = parser.add_subparsers(dest="command", metavar="<명령>", title="명령")
    commands.required = True

    def add_command(
        group: argparse._SubParsersAction[KoreanArgumentParser],
        name: str,
        summary: str,
        handler: Handler | None = None,
        epilog: str | None = None,
    ) -> KoreanArgumentParser:
        sub = group.add_parser(
            name,
            help=summary,
            description=summary,
            epilog=epilog,
            parents=[common],
            add_help=False,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        _add_help(sub)
        if handler is not None:
            sub.set_defaults(handler=handler)
        return sub

    # add
    add_command(
        commands, "add", "거래 추가 (날짜/타입/카테고리/금액/메모/태그를 차례로 입력)", cmd_add,
        epilog=f"예시:\n  {PROG} add",
    )

    # list
    p = add_command(commands, "list", "거래 목록 (최신순)", cmd_list, epilog=f"예시:\n  {PROG} list --limit 5")
    p.add_argument("--limit", type=positive_int, default=DEFAULT_LIMIT, metavar="N", help=f"보여 줄 개수 (기본: {DEFAULT_LIMIT})")

    # search
    p = add_command(
        commands, "search", "조건으로 거래 검색 (최신순)", cmd_search,
        epilog=(
            "예시:\n"
            f"  {PROG} search --from 2026-11-01 --to 2026-11-30 --category food\n"
            f"  {PROG} search --type income\n"
            f"  {PROG} search --q 점심 --tag meal"
        ),
    )
    p.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD", help="이 날짜부터 (포함)")
    p.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD", help="이 날짜까지 (포함)")
    p.add_argument("--category", help="카테고리")
    p.add_argument("--type", help="income 또는 expense")
    p.add_argument("--q", metavar="KEYWORD", help="메모에 들어 있는 글자 (대소문자 무시)")
    p.add_argument("--tag", help="태그 (대소문자 무시)")
    p.add_argument("--limit", type=positive_int, metavar="N", help="최대 개수 (기본: 전부)")

    # summary
    p = add_command(
        commands, "summary", "월별 요약 (수입/지출/잔액, 지출 TOP N, 예산 사용률)", cmd_summary,
        epilog=f"예시:\n  {PROG} summary --month 2026-11 --top 3",
    )
    p.add_argument("--month", required=True, metavar="YYYY-MM", help="요약할 월")
    p.add_argument("--top", type=positive_int, default=DEFAULT_TOP, metavar="N", help=f"지출 상위 카테고리 개수 (기본: {DEFAULT_TOP})")

    # budget
    budget = add_command(commands, "budget", "월 예산 설정/조회")
    budget_commands = budget.add_subparsers(dest="budget_command", metavar="<set|list>", title="명령")
    budget_commands.required = True
    p = add_command(
        budget_commands, "set", "월 예산 저장 (같은 달이 있으면 바꿈)", cmd_budget_set,
        epilog=f"예시:\n  {PROG} budget set --month 2026-11 --amount 500000",
    )
    p.add_argument("--month", required=True, metavar="YYYY-MM", help="예산을 정할 월")
    p.add_argument("--amount", required=True, metavar="AMOUNT", help="예산 (양수 정수)")
    add_command(budget_commands, "list", "저장된 월 예산 목록", cmd_budget_list)

    # category
    category = add_command(commands, "category", "카테고리 추가/목록/삭제")
    category_commands = category.add_subparsers(dest="category_command", metavar="<add|list|remove>", title="명령")
    category_commands.required = True
    p = add_command(
        category_commands, "add", "카테고리 추가 (--name이 없으면 입력받음)", cmd_category_add,
        epilog=f"예시:\n  {PROG} category add\n  {PROG} category add --name cafe",
    )
    p.add_argument("--name", help="추가할 카테고리 이름")
    add_command(category_commands, "list", "카테고리 목록 (카테고리별 거래 수 포함)", cmd_category_list)
    p = add_command(
        category_commands, "remove", "카테고리 삭제 (사용 중이면 --replace로 옮겨야 삭제됨)", cmd_category_remove,
        epilog=(
            "사용 중인 카테고리는 그냥 지울 수 없습니다.\n"
            "--replace로 대체 카테고리를 주면 거래를 옮긴 뒤 지웁니다.\n\n"
            "예시:\n"
            f"  {PROG} category remove --name cafe\n"
            f"  {PROG} category remove --name cafe --replace food"
        ),
    )
    p.add_argument("--name", help="삭제할 카테고리 이름")
    p.add_argument("--replace", metavar="CATEGORY", help="이 카테고리를 쓰던 거래를 옮길 대체 카테고리")

    # update
    p = add_command(
        commands, "update", "거래 수정 (옵션 방식: 바꿀 항목만 지정)", cmd_update,
        epilog=(
            "지정한 항목만 바뀌고 나머지는 그대로입니다. --memo \"\", --tags \"\"는 값을 비웁니다.\n\n"
            "예시:\n"
            f"  {PROG} update --id TX-000003 --amount 12000 --memo 저녁"
        ),
    )
    p.add_argument("--id", required=True, help="수정할 거래 id (예: TX-000003)")
    p.add_argument("--date", metavar="YYYY-MM-DD", help="날짜")
    p.add_argument("--type", help="income 또는 expense")
    p.add_argument("--category", help="카테고리 (등록된 것만)")
    p.add_argument("--amount", metavar="AMOUNT", help="금액 (양수 정수)")
    p.add_argument("--memo", help="메모")
    p.add_argument("--tags", help="태그 (쉼표 구분, 기존 태그를 통째로 바꿈)")

    # delete
    p = add_command(commands, "delete", "거래 삭제", cmd_delete, epilog=f"예시:\n  {PROG} delete --id TX-000003")
    p.add_argument("--id", required=True, help="삭제할 거래 id")

    # import
    p = add_command(
        commands, "import", "CSV에서 거래 가져오기", cmd_import,
        epilog=(
            "CSV 스키마: date,type,category,amount,memo,tags (UTF-8, 헤더 포함)\n"
            "기본은 부분 성공입니다: 오류 행은 건너뛰고 줄 번호와 이유를 보여 줍니다.\n\n"
            "예시:\n"
            f"  {PROG} import --from samples/import_sample.csv\n"
            f"  {PROG} import --from samples/import_broken.csv --strict"
        ),
    )
    p.add_argument("--from", dest="source", required=True, metavar="CSV", help="가져올 CSV 파일")
    p.add_argument("--strict", action="store_true", help="오류 행이 하나라도 있으면 한 건도 가져오지 않음")

    # export
    p = add_command(
        commands, "export", "조건에 맞는 거래를 CSV로 내보내기", cmd_export,
        epilog=(
            "--month 또는 --from/--to 중 하나 이상이 필요합니다.\n\n"
            "예시:\n"
            f"  {PROG} export --out export.csv --month 2026-11\n"
            f"  {PROG} export --out export.csv --from 2026-11-01 --to 2026-11-15"
        ),
    )
    p.add_argument("--out", required=True, metavar="CSV", help="저장할 CSV 파일")
    p.add_argument("--month", metavar="YYYY-MM", help="이 달의 거래")
    p.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD", help="이 날짜부터 (포함)")
    p.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD", help="이 날짜까지 (포함)")

    return parser


def _add_help(parser: argparse.ArgumentParser) -> None:
    parser._optionals.title = "옵션"
    parser.add_argument("--help", action="help", default=argparse.SUPPRESS, help="사용법을 보여 주고 종료합니다")


# ---------------------------------------------------------------- 진입점


@handle_errors
def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app = open_app(Path(args.data_dir))
    handler: Handler = args.handler
    return handler(app, args)
