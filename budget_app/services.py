"""서비스 계층: 가계부의 규칙을 담당한다.

저장소(storage.py)는 파일을 읽고 쓰기만 하고, 아래 규칙은 모두 여기서 지킨다.

- 거래의 카테고리는 등록된 카테고리여야 한다.
- 사용 중인 카테고리는 대체 카테고리 없이 지울 수 없다.
- 목록/검색 결과는 최신순이다.
- 월 요약에는 예산 사용률과 초과 여부가 들어간다.

출력(print)은 하지 않는다. 결과를 값으로 돌려주면 CLI가 화면에 맞게 출력한다.
"""

from __future__ import annotations

import heapq
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from .csv_io import iter_csv_rows, row_to_input, write_csv
from .errors import NotFoundError, ValidationError
from .models import Budget, Transaction, TransactionInput, TransactionPatch, TxType
from .storage import BudgetStore, CategoryStore, TransactionRepository

# ---------------------------------------------------------------- 검색 조건과 스트리밍 도구


@dataclass(frozen=True, slots=True)
class SearchFilter:
    """search/export/summary가 함께 쓰는 조건. None인 조건은 검사하지 않는다."""

    date_from: str | None = None  # YYYY-MM-DD (포함)
    date_to: str | None = None  # YYYY-MM-DD (포함)
    month: str | None = None  # YYYY-MM
    category: str | None = None
    type: TxType | None = None
    keyword: str | None = None  # 메모에 들어 있는 글자 (대소문자 무시)
    tag: str | None = None  # 태그 중 하나와 같음 (대소문자 무시)

    def matches(self, tx: Transaction) -> bool:
        if self.date_from is not None and tx.date < self.date_from:
            return False
        if self.date_to is not None and tx.date > self.date_to:
            return False
        if self.month is not None and tx.month != self.month:
            return False
        if self.category is not None and tx.category != self.category:
            return False
        if self.type is not None and tx.type != self.type:
            return False
        if self.keyword is not None and self.keyword.lower() not in tx.memo.lower():
            return False
        if self.tag is not None and self.tag.lower() not in (t.lower() for t in tx.tags):
            return False
        return True


def filter_transactions(source: Iterable[Transaction], condition: SearchFilter) -> Iterator[Transaction]:
    """조건에 맞는 거래만 하나씩 흘려보내는 제너레이터. 맞지 않는 거래는 바로 버려진다."""
    return (tx for tx in source if condition.matches(tx))


def latest_first(source: Iterable[Transaction], limit: int | None = None) -> list[Transaction]:
    """최신순으로 정렬한다.

    limit이 있으면 heapq.nlargest로 "지금까지 본 것 중 최신 limit개"만 들고 있으면서 스트림을 끝까지 읽는다.
    그래서 거래가 10만 건이어도 메모리에는 limit개만 남는다.
    limit이 없으면(search 전체 결과) 조건에 맞은 거래만 모아서 정렬한다.
    """
    if limit is None:
        return sorted(source, key=Transaction.sort_key, reverse=True)
    return heapq.nlargest(limit, source, key=Transaction.sort_key)


# ---------------------------------------------------------------- 결과 값


@dataclass(frozen=True, slots=True)
class MonthlySummary:
    month: str
    count: int  # 그 달 거래 건수
    income: int
    expense: int
    top_expenses: list[tuple[str, int]]  # (카테고리, 지출 합계), 큰 순서
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def usage_rate(self) -> float | None:
        """예산 대비 지출 비율(%)."""
        if self.budget is None:
            return None
        return self.expense / self.budget * 100

    @property
    def over_budget(self) -> int:
        """예산을 넘은 금액. 넘지 않았거나 예산이 없으면 0."""
        if self.budget is None:
            return 0
        return max(0, self.expense - self.budget)


@dataclass(slots=True)
class ImportReport:
    imported: list[Transaction] = field(default_factory=list)
    skipped: list[tuple[int, str]] = field(default_factory=list)  # (CSV 줄 번호, 이유)
    rolled_back: bool = False  # --strict에서 오류 행 때문에 하나도 반영하지 않음


# ---------------------------------------------------------------- 서비스


class TransactionService:
    """거래 추가/조회/검색/수정/삭제와 CSV 가져오기/내보내기."""

    def __init__(self, repo: TransactionRepository, categories: CategoryStore) -> None:
        self._repo = repo
        self._categories = categories

    def add(self, item: TransactionInput) -> Transaction:
        self._require_category(item.category)
        return self._repo.add(item)

    def recent(self, limit: int) -> list[Transaction]:
        return latest_first(self._repo, limit)

    def search(self, condition: SearchFilter, limit: int | None = None) -> list[Transaction]:
        return latest_first(filter_transactions(self._repo, condition), limit)

    def update(self, tx_id: str, patch: TransactionPatch) -> tuple[Transaction, Transaction]:
        """(수정 전, 수정 후)를 돌려준다."""
        if patch.category is not None:
            self._require_category(patch.category)
        before: list[Transaction] = []

        def change(tx: Transaction) -> Transaction:
            before.append(tx)
            return patch.apply(tx)

        after = self._repo.update(tx_id, change)
        return before[0], after

    def delete(self, tx_id: str) -> Transaction:
        return self._repo.delete(tx_id)

    def import_csv(self, path: Path, *, strict: bool = False) -> ImportReport:
        """CSV를 검증한 뒤 올바른 행만 저장한다(부분 성공).

        1) 모든 행을 먼저 검증한다. 이 단계에서는 저장 파일을 건드리지 않는다.
        2) 깨진 행은 (줄 번호, 이유)로 모은다.
        3) strict면 깨진 행이 하나라도 있을 때 아무것도 저장하지 않는다(롤백과 같은 결과).
           아니면 올바른 행만 한 번에 덧붙인다.
        """
        categories = set(self._categories.names())
        report = ImportReport()
        valid: list[TransactionInput] = []
        for line_no, row in iter_csv_rows(path):
            try:
                valid.append(row_to_input(row, categories))
            except ValidationError as e:
                report.skipped.append((line_no, e.message))
        if strict and report.skipped:
            report.rolled_back = True
            return report
        if valid:
            report.imported = self._repo.add_many(valid)
        return report

    def export_csv(self, path: Path, condition: SearchFilter) -> int:
        """조건에 맞는 거래를 저장 순서대로 한 건씩 CSV에 쓴다. 쓴 건수를 돌려준다."""
        return write_csv(path, filter_transactions(self._repo, condition))

    def _require_category(self, name: str) -> None:
        if not self._categories.exists(name):
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"category list로 목록을 확인하거나, 먼저 등록하세요: category add --name {name}",
            )


class CategoryService:
    """카테고리 추가/목록/삭제. 삭제할 때 거래에서 쓰는지 확인한다."""

    def __init__(self, categories: CategoryStore, repo: TransactionRepository) -> None:
        self._categories = categories
        self._repo = repo

    def names(self) -> list[str]:
        return self._categories.names()

    def usage(self) -> list[tuple[str, int]]:
        """(카테고리, 사용 중인 거래 수) 목록. 거래 파일은 한 번만 훑는다."""
        counts = Counter(tx.category for tx in self._repo)
        return [(name, counts[name]) for name in self._categories.names()]

    def add(self, name: str) -> None:
        if self._categories.exists(name):
            raise ValidationError(f"이미 등록된 카테고리입니다: {name}", "category list로 목록을 확인하세요.")
        self._categories.add(name)

    def remove(self, name: str, replace_with: str | None = None) -> int:
        """카테고리를 지운다. 쓰는 거래가 있으면 replace_with로 옮긴 뒤 지우고, 옮긴 건수를 돌려준다.

        쓰는 거래가 있는데 replace_with가 없으면 삭제를 막는다.
        순서: 거래를 먼저 옮기고 → 카테고리를 지운다.
        둘 사이에서 프로그램이 멈춰도 "카테고리는 남아 있고 거래는 옮겨진" 상태라 데이터가 어긋나지 않는다.
        """
        if not self._categories.exists(name):
            raise NotFoundError(f"등록되지 않은 카테고리입니다: {name}", "category list로 목록을 확인하세요.")
        in_use = sum(1 for tx in self._repo if tx.category == name)
        moved = 0
        if in_use:
            if replace_with is None:
                raise ValidationError(
                    f"카테고리 '{name}'을(를) 쓰는 거래가 {in_use}건 있어 삭제할 수 없습니다.",
                    f"거래를 다른 카테고리로 옮기면서 지우려면: category remove --name {name} --replace <카테고리>",
                )
            if replace_with == name:
                raise ValidationError("삭제할 카테고리와 대체 카테고리가 같습니다.", "다른 카테고리를 지정하세요.")
            if not self._categories.exists(replace_with):
                raise ValidationError(
                    f"대체 카테고리가 등록되어 있지 않습니다: {replace_with}",
                    f"먼저 등록하세요: category add --name {replace_with}",
                )
            moved = self._repo.replace_category(name, replace_with)
        self._categories.remove(name)
        return moved


class BudgetService:
    """월 예산 저장/조회와 월별 요약(예산 사용률 포함)."""

    def __init__(self, budgets: BudgetStore, repo: TransactionRepository) -> None:
        self._budgets = budgets
        self._repo = repo

    def set(self, month: str, amount: int) -> Budget | None:
        """예산을 저장하고, 같은 달의 이전 예산이 있었으면 돌려준다."""
        return self._budgets.set(Budget(month=month, amount=amount))

    def list_budgets(self) -> list[Budget]:
        return list(self._budgets)

    def summarize(self, month: str, top: int = 3) -> MonthlySummary:
        """해당 월 거래를 한 번만 훑으면서 수입/지출/카테고리별 지출을 더한다."""
        count = income = expense = 0
        by_category: Counter[str] = Counter()
        for tx in filter_transactions(self._repo, SearchFilter(month=month)):
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        budget = self._budgets.get(month)
        return MonthlySummary(
            month=month,
            count=count,
            income=income,
            expense=expense,
            top_expenses=by_category.most_common(top),
            budget=budget.amount if budget else None,
        )
