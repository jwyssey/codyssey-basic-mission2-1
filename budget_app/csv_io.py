"""import/export용 CSV 읽기·쓰기.

CSV 스키마 (UTF-8, 첫 줄 헤더 포함)

| column   | required | 설명               |
|----------|----------|--------------------|
| date     | Y        | YYYY-MM-DD         |
| type     | Y        | income / expense   |
| category | Y        | 등록된 카테고리    |
| amount   | Y        | 양수 정수          |
| memo     | N        | 문자열             |
| tags     | N        | 쉼표(,) 구분 문자열 |

저장 파일(JSONL)과 달리 id는 CSV에 넣지 않는다.
import할 때 새 id를 붙이기 때문에, export한 파일을 그대로 다시 import할 수 있다.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Collection, Iterable, Iterator
from pathlib import Path
from typing import TypeVar

from .errors import AppError, StorageError, ValidationError
from .models import (
    Transaction,
    TransactionInput,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_memo,
    parse_tags,
    parse_type,
)
from .storage import atomic_open

CSV_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount")

CsvRow = dict[str, str]
T = TypeVar("T")


def iter_csv_rows(path: Path) -> Iterator[tuple[int, CsvRow]]:
    """CSV를 한 행씩 (줄 번호, {컬럼: 값})으로 내보내는 제너레이터.

    헤더가 스키마와 맞지 않거나 파일을 읽을 수 없으면 StorageError/ValidationError를 낸다.
    이런 파일 단위 오류는 한 행도 가져오지 않는다.
    """
    try:
        # utf-8-sig: 엑셀이 붙이는 BOM이 있어도, 없어도 UTF-8로 읽는다.
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            header = [h.strip() for h in (reader.fieldnames or [])]
            if not header:
                raise ValidationError(
                    f"CSV 파일이 비어 있거나 헤더가 없습니다: {path}",
                    "첫 줄에 date,type,category,amount,memo,tags 헤더를 넣으세요.",
                )
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                raise ValidationError(
                    f"CSV 헤더에 필수 컬럼이 없습니다: {', '.join(missing)}",
                    "헤더는 date,type,category,amount,memo,tags 입니다 (memo, tags는 생략 가능).",
                )
            reader.fieldnames = header
            for row in reader:
                if None in row:  # 헤더보다 값이 많은 행
                    yield reader.line_num, {"__extra__": "1"}
                    continue
                yield reader.line_num, {k: (v or "") for k, v in row.items()}
    except FileNotFoundError:
        raise StorageError(
            f"가져올 파일이 없습니다: {path}",
            "--from 경로가 맞는지 확인하세요.",
        ) from None
    except UnicodeDecodeError:
        raise StorageError(
            f"CSV 파일을 UTF-8로 읽을 수 없습니다: {path}",
            "엑셀이라면 'CSV UTF-8(쉼표로 분리)' 형식으로 다시 저장하세요.",
        ) from None
    except csv.Error as e:
        raise StorageError(f"CSV 형식이 올바르지 않습니다: {e}", "따옴표가 짝이 맞는지 확인하세요.") from None
    except IsADirectoryError:
        raise StorageError(f"파일이 아니라 폴더입니다: {path}", "CSV 파일 경로를 지정하세요.") from None
    except OSError as e:
        raise StorageError(f"CSV 파일을 읽을 수 없습니다: {path} ({e.strerror})", "파일 권한을 확인하세요.") from None


def row_to_input(row: CsvRow, categories: Collection[str]) -> TransactionInput:
    """CSV 한 행을 검증해서 TransactionInput으로 만든다.

    add에서 쓰는 parse_* 함수를 그대로 써서 검증 규칙을 같게 맞춘다.
    잘못된 컬럼이 여러 개면 이유를 모두 모아서 한 번에 알려 준다.
    """
    if "__extra__" in row:
        raise ValidationError("값의 개수가 헤더보다 많습니다 (메모에 쉼표가 있으면 큰따옴표로 감싸세요)")

    def parse_registered_category(text: str) -> str:
        name = parse_category_name(text)
        if name not in categories:
            raise ValidationError(f"등록되지 않은 카테고리입니다: {name}")
        return name

    errors: list[str] = []
    tx_type = _parse_column(row, "type", parse_type, errors)
    tx_date = _parse_column(row, "date", parse_date, errors)
    amount = _parse_column(row, "amount", parse_amount, errors)
    category = _parse_column(row, "category", parse_registered_category, errors)
    memo = _parse_column(row, "memo", parse_memo, errors)
    if tx_type is None or tx_date is None or amount is None or category is None or memo is None:
        raise ValidationError(" / ".join(errors))
    return TransactionInput(
        type=tx_type,
        date=tx_date,
        amount=amount,
        category=category,
        memo=memo,
        tags=parse_tags(row.get("tags", "")),
    )


def _parse_column(row: CsvRow, column: str, parse: Callable[[str], T], errors: list[str]) -> T | None:
    """parse가 실패하면 None을 돌려주고 이유를 errors에 쌓는다."""
    try:
        return parse(row.get(column, ""))
    except AppError as e:
        errors.append(f"{column}: {e.message}")
        return None


def write_csv(path: Path, transactions: Iterable[Transaction]) -> int:
    """거래를 CSV로 쓴다. 한 건씩 받아 바로 쓰므로 거래 목록 전체를 메모리에 모으지 않는다.

    임시 파일에 다 쓴 뒤 out 경로로 바꾸기 때문에, 중간에 실패해도 반쯤 쓴 CSV가 남지 않는다.
    """
    if path.is_dir():
        raise StorageError(f"--out이 폴더입니다: {path}", "파일 이름까지 지정하세요. 예: --out export.csv")
    target_dir = path.parent
    if not target_dir.is_dir():
        raise StorageError(f"저장할 폴더가 없습니다: {target_dir}", "폴더를 먼저 만들거나 --out 경로를 확인하세요.")
    count = 0
    try:
        with atomic_open(path, newline="") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_COLUMNS)
            for tx in transactions:
                writer.writerow([tx.date, tx.type, tx.category, tx.amount, tx.memo, ",".join(tx.tags)])
                count += 1
    except OSError as e:
        raise StorageError(f"CSV 파일을 쓸 수 없습니다: {path} ({e.strerror})", "경로와 쓰기 권한을 확인하세요.") from None
    return count
