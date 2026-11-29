"""파일 저장소 (JSONL).

저장 파일 3개를 클래스 하나씩 맡는다.

- TransactionRepository → transactions.jsonl
- CategoryStore         → categories.jsonl
- BudgetStore           → budgets.jsonl

이 모듈은 "파일에 어떻게 읽고 쓰는가"만 책임진다.
"카테고리가 등록돼 있어야 한다", "사용 중인 카테고리는 지울 수 없다" 같은 규칙은 services.py가 맡는다.

파일을 바꾸는 방법은 두 가지다.

- append : 끝에 줄을 덧붙인다 (add, import, category add)
- rewrite: 임시 파일에 새 내용을 다 쓴 뒤 os.replace로 원본과 바꾼다 (update, delete, budget set ...)
           쓰는 도중 오류가 나거나 프로그램이 꺼져도 원본은 그대로 남는다. (atomic_open)
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, TextIO

from .errors import NotFoundError, StorageError, ValidationError
from .models import Budget, Transaction, TransactionInput, format_id, id_number

DEFAULT_CATEGORIES: tuple[str, ...] = (
    "food",
    "transport",
    "rent",
    "shopping",
    "salary",
    "allowance",
    "etc",
)


class JsonlFile:
    """JSONL 파일 하나를 다루는 저수준 도구. 한 줄 = JSON 객체 하나."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure_exists(self) -> bool:
        """파일이 없으면 빈 파일을 만든다. 새로 만들었으면 True."""
        if self.path.exists():
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.touch()
        except OSError as e:
            raise StorageError(
                f"저장 파일을 만들 수 없습니다: {self.path} ({e.strerror})",
                "--data-dir로 쓰기 권한이 있는 폴더를 지정하세요.",
            ) from None
        return True

    def is_empty(self) -> bool:
        return not any(True for _ in self.iter_records())

    def iter_records(self) -> Iterator[tuple[int, dict[str, Any]]]:
        """(줄 번호, dict)를 한 줄씩 내보내는 제너레이터.

        파일 객체를 for로 돌리면 한 번에 한 줄만 메모리에 올라온다.
        그래서 거래가 아무리 많아도 메모리 사용량이 파일 크기에 비례해 늘지 않는다.
        """
        try:
            with self.path.open("r", encoding="utf-8") as f:
                for line_no, line in enumerate(f, start=1):
                    if not line.strip():
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        raise self.broken_line(line_no, "JSON 형식이 아닙니다") from None
                    if not isinstance(record, dict):
                        raise self.broken_line(line_no, "JSON 객체({...})가 아닙니다")
                    yield line_no, record
        except FileNotFoundError:
            return
        except UnicodeDecodeError:
            raise StorageError(
                f"{self.path.name}을(를) UTF-8로 읽을 수 없습니다.",
                f"{self.path} 파일 인코딩을 UTF-8로 바꾸세요.",
            ) from None
        except OSError as e:
            raise StorageError(
                f"{self.path}을(를) 읽을 수 없습니다 ({e.strerror}).",
                "파일 권한과 경로를 확인하세요.",
            ) from None

    def append(self, records: Iterable[dict[str, Any]]) -> None:
        """레코드를 파일 끝에 덧붙인다. 여러 줄도 write 한 번으로 쓴다."""
        text = "".join(_dump(r) for r in records)
        if not text:
            return
        try:
            with self.path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            raise StorageError(
                f"{self.path}에 저장하지 못했습니다 ({e.strerror}).",
                "디스크 공간과 쓰기 권한을 확인하세요.",
            ) from None

    def rewrite(self, records: Iterable[dict[str, Any]]) -> None:
        """파일 내용을 records로 통째로 바꾼다 (atomic_open 사용).

        records는 원본을 읽는 제너레이터여도 된다. 원본은 마지막 교체 순간까지 건드리지 않기 때문이다.
        records를 만드는 도중 예외가 나면(예: 없는 id) 임시 파일만 지우고 예외를 그대로 올린다.
        """
        try:
            with atomic_open(self.path) as f:
                for record in records:
                    f.write(_dump(record))
        except OSError as e:
            raise StorageError(
                f"{self.path}을(를) 저장하지 못했습니다 ({e.strerror}). 원본 파일은 바뀌지 않았습니다.",
                "디스크 공간과 쓰기 권한을 확인하세요.",
            ) from None

    def broken_line(self, line_no: int, reason: str) -> StorageError:
        return StorageError(
            f"{self.path.name} {line_no}번째 줄을 읽을 수 없습니다 ({reason}).",
            f"{self.path} 파일을 열어 {line_no}번째 줄을 고치거나 지운 뒤 다시 실행하세요.",
        )


def _dump(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False) + "\n"


@contextmanager
def atomic_open(path: Path, *, newline: str = "\n") -> Iterator[TextIO]:
    """path를 안전하게 통째로 바꿔 쓰기 위한 with 블록.

    1) path와 같은 폴더에 임시 파일을 만들어 돌려준다. 호출한 쪽은 여기에 새 내용을 쓴다.
    2) with 블록이 오류 없이 끝나면 flush + fsync로 디스크에 확실히 기록하고,
    3) os.replace로 원본과 바꾼다. 같은 폴더 안의 rename이라 "옛 파일" 아니면 "새 파일"만 보인다.

    블록 안에서 예외가 나거나 프로그램이 중간에 꺼지면 임시 파일만 버려지고 원본은 그대로 남는다.
    """
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as f:
            yield f
            f.flush()
            os.fsync(f.fileno())
        _copy_mode(path, tmp_name)
        os.replace(tmp_name, path)
    except BaseException:
        with suppress(OSError):
            os.unlink(tmp_name)
        raise


def _copy_mode(original: Path, tmp_name: str) -> None:
    """mkstemp는 권한을 0600으로 만들기 때문에 원본 권한(없으면 0644)으로 맞춘다."""
    try:
        mode = stat.S_IMODE(original.stat().st_mode)
    except OSError:
        mode = 0o644
    with suppress(OSError):
        os.chmod(tmp_name, mode)


class TransactionRepository:
    """거래 저장소. transactions.jsonl 읽기/쓰기만 책임진다."""

    FILE_NAME = "transactions.jsonl"

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / self.FILE_NAME)

    @property
    def path(self) -> Path:
        return self._file.path

    def ensure_exists(self) -> bool:
        return self._file.ensure_exists()

    def __iter__(self) -> Iterator[Transaction]:
        """저장된 거래를 파일 순서대로 하나씩 내보내는 제너레이터."""
        for line_no, record in self._file.iter_records():
            try:
                yield Transaction.from_dict(record)
            except ValidationError as e:
                raise StorageError(
                    f"{self.FILE_NAME} {line_no}번째 줄의 값이 올바르지 않습니다: {e.message}",
                    f"{self.path} 파일을 열어 {line_no}번째 줄을 고치거나 지운 뒤 다시 실행하세요.",
                ) from None

    def next_id(self) -> str:
        """지금까지 나온 가장 큰 번호 + 1. 파일을 한 줄씩 훑어서 구한다."""
        last = max((id_number(tx.id) for tx in self), default=0)
        return format_id(last + 1)

    def get(self, tx_id: str) -> Transaction:
        for tx in self:
            if tx.id == tx_id:
                return tx
        raise _not_found(tx_id)

    def add(self, item: TransactionInput) -> Transaction:
        return self.add_many([item])[0]

    def add_many(self, items: list[TransactionInput]) -> list[Transaction]:
        """여러 건에 이어지는 id를 붙여 한 번에 덧붙인다."""
        start = id_number(self.next_id())
        created = [item.with_id(format_id(start + i)) for i, item in enumerate(items)]
        self._file.append(tx.to_dict() for tx in created)
        return created

    def update(self, tx_id: str, change: Callable[[Transaction], Transaction]) -> Transaction:
        """tx_id 거래를 change(기존 거래)의 결과로 바꾼다. 원자적 교체(rewrite)를 쓴다."""
        updated: Transaction | None = None

        def rows() -> Iterator[dict[str, Any]]:
            nonlocal updated
            for tx in self:
                if tx.id == tx_id:
                    updated = change(tx)
                    yield updated.to_dict()
                else:
                    yield tx.to_dict()
            if updated is None:
                raise _not_found(tx_id)  # 임시 파일만 버려지고 원본은 그대로

        self._file.rewrite(rows())
        assert updated is not None
        return updated

    def delete(self, tx_id: str) -> Transaction:
        """tx_id 거래를 뺀 나머지로 파일을 다시 쓴다."""
        deleted: Transaction | None = None

        def rows() -> Iterator[dict[str, Any]]:
            nonlocal deleted
            for tx in self:
                if tx.id == tx_id:
                    deleted = tx
                    continue
                yield tx.to_dict()
            if deleted is None:
                raise _not_found(tx_id)

        self._file.rewrite(rows())
        assert deleted is not None
        return deleted

    def replace_category(self, old: str, new: str) -> int:
        """old 카테고리를 쓰는 거래를 모두 new로 바꾸고, 바꾼 건수를 돌려준다."""
        moved = 0

        def rows() -> Iterator[dict[str, Any]]:
            nonlocal moved
            for tx in self:
                if tx.category == old:
                    moved += 1
                    data = tx.to_dict()
                    data["category"] = new
                    yield data
                else:
                    yield tx.to_dict()

        self._file.rewrite(rows())
        return moved


def _not_found(tx_id: str) -> NotFoundError:
    return NotFoundError(
        f"id={tx_id} 거래가 없습니다.",
        "list 또는 search로 id를 확인하세요.",
    )


class CategoryStore:
    """카테고리 저장소. categories.jsonl에 {"name": ...}을 한 줄씩 저장한다."""

    FILE_NAME = "categories.jsonl"

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / self.FILE_NAME)

    @property
    def path(self) -> Path:
        return self._file.path

    def ensure_initialized(self) -> bool:
        """파일이 없거나 비어 있으면 기본 카테고리를 만든다(안 A). 만들었으면 True."""
        self._file.ensure_exists()
        if not self._file.is_empty():
            return False
        self._file.rewrite({"name": name} for name in DEFAULT_CATEGORIES)
        return True

    def names(self) -> list[str]:
        result: list[str] = []
        for line_no, record in self._file.iter_records():
            name = record.get("name")
            if not isinstance(name, str) or not name.strip():
                raise self._file.broken_line(line_no, "name 값이 없습니다")
            result.append(name)
        return result

    def exists(self, name: str) -> bool:
        return name in self.names()

    def add(self, name: str) -> None:
        self._file.append([{"name": name}])

    def remove(self, name: str) -> None:
        self._file.rewrite({"name": n} for n in self.names() if n != name)


class BudgetStore:
    """월 예산 저장소. budgets.jsonl에 {"month": "YYYY-MM", "amount": 정수}를 저장한다."""

    FILE_NAME = "budgets.jsonl"

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / self.FILE_NAME)

    @property
    def path(self) -> Path:
        return self._file.path

    def ensure_exists(self) -> bool:
        return self._file.ensure_exists()

    def __iter__(self) -> Iterator[Budget]:
        for line_no, record in self._file.iter_records():
            try:
                yield Budget.from_dict(record)
            except ValidationError as e:
                raise StorageError(
                    f"{self.FILE_NAME} {line_no}번째 줄의 값이 올바르지 않습니다: {e.message}",
                    f"{self.path} 파일을 열어 {line_no}번째 줄을 고치거나 지운 뒤 다시 실행하세요.",
                ) from None

    def get(self, month: str) -> Budget | None:
        for budget in self:
            if budget.month == month:
                return budget
        return None

    def set(self, budget: Budget) -> Budget | None:
        """월 예산을 저장한다. 같은 달 예산이 있으면 바꾸고, 이전 값을 돌려준다."""
        budgets = {b.month: b for b in self}  # 한 달에 한 줄이라 작다 (10년 = 120줄)
        previous = budgets.get(budget.month)
        budgets[budget.month] = budget
        self._file.rewrite(b.to_dict() for b in sorted(budgets.values(), key=lambda b: b.month))
        return previous
