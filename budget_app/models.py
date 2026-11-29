"""데이터 모델과 입력값 검증.

- Transaction / TransactionInput / Budget: 데이터 구조 (dataclass)
- parse_* 함수: 사용자가 입력한 문자열을 검증해서 올바른 타입으로 바꾼다.
  add(대화형), update(옵션), import(CSV)가 모두 같은 함수를 쓰기 때문에
  입력 경로가 달라도 검증 규칙은 하나다.

파일 입출력은 이 모듈에서 하지 않는다 (storage.py 담당).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields, replace
from datetime import date
from typing import Any, Literal, cast

from .errors import ValidationError

TxType = Literal["income", "expense"]
TX_TYPES: tuple[TxType, ...] = ("income", "expense")

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MONTH_RE = re.compile(r"\d{4}-\d{2}")
_AMOUNT_RE = re.compile(r"\d+")
_ID_RE = re.compile(r"TX-(\d+)")


@dataclass(frozen=True, slots=True)
class TransactionInput:
    """id가 붙기 전의 거래. add와 import가 만든다."""

    type: TxType
    date: str  # YYYY-MM-DD
    amount: int  # 양수 정수 (원)
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    def with_id(self, tx_id: str) -> Transaction:
        return Transaction(
            id=tx_id,
            type=self.type,
            date=self.date,
            amount=self.amount,
            category=self.category,
            memo=self.memo,
            tags=self.tags,
        )


@dataclass(frozen=True, slots=True)
class Transaction:
    """저장된 거래 한 건. frozen이라 수정할 때는 dataclasses.replace로 새 객체를 만든다."""

    id: str  # TX-000001 형식, 유일
    type: TxType
    date: str  # YYYY-MM-DD
    amount: int  # 양수 정수 (원)
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    @property
    def month(self) -> str:
        """YYYY-MM"""
        return self.date[:7]

    def sort_key(self) -> tuple[str, int]:
        """최신순 정렬 기준: 날짜가 늦을수록, 같은 날이면 나중에 등록한(id 번호가 큰) 거래가 먼저."""
        return (self.date, id_number(self.id))

    def to_dict(self) -> dict[str, Any]:
        """JSONL 한 줄로 저장할 dict."""
        return {
            "id": self.id,
            "type": self.type,
            "date": self.date,
            "amount": self.amount,
            "category": self.category,
            "memo": self.memo,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaction:
        """저장 파일에서 읽은 dict를 검증해서 Transaction으로 만든다.

        파일을 사람이 직접 고쳐서 값이 틀어졌을 수 있으므로 여기서도 다시 검증한다.
        """
        tx_id = data.get("id")
        if not isinstance(tx_id, str) or not _ID_RE.fullmatch(tx_id):
            raise ValidationError(f"id 형식이 올바르지 않습니다: {tx_id!r}")
        amount = data.get("amount")
        if type(amount) is not int or amount <= 0:
            raise ValidationError(f"amount는 양수 정수여야 합니다: {amount!r}")
        memo = data.get("memo", "")
        tags = data.get("tags", [])
        if not isinstance(memo, str):
            raise ValidationError(f"memo는 문자열이어야 합니다: {memo!r}")
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise ValidationError(f"tags는 문자열 목록이어야 합니다: {tags!r}")
        return cls(
            id=tx_id,
            type=parse_type(str(data.get("type", ""))),
            date=parse_date(str(data.get("date", ""))),
            amount=amount,
            category=parse_category_name(str(data.get("category", ""))),
            memo=memo,
            tags=tuple(tags),
        )


@dataclass(frozen=True, slots=True)
class TransactionPatch:
    """update에서 바꿀 필드만 담는다. None인 필드는 그대로 둔다."""

    type: TxType | None = None
    date: str | None = None
    amount: int | None = None
    category: str | None = None
    memo: str | None = None
    tags: tuple[str, ...] | None = None

    def changes(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self) if getattr(self, f.name) is not None}

    def is_empty(self) -> bool:
        return not self.changes()

    def apply(self, tx: Transaction) -> Transaction:
        return replace(tx, **self.changes())


@dataclass(frozen=True, slots=True)
class Budget:
    """월 예산 한 건."""

    month: str  # YYYY-MM
    amount: int  # 양수 정수 (원)

    def to_dict(self) -> dict[str, Any]:
        return {"month": self.month, "amount": self.amount}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Budget:
        amount = data.get("amount")
        if type(amount) is not int or amount <= 0:
            raise ValidationError(f"amount는 양수 정수여야 합니다: {amount!r}")
        return cls(month=parse_month(str(data.get("month", ""))), amount=amount)


# ---------------------------------------------------------------- id


def format_id(number: int) -> str:
    return f"TX-{number:06d}"


def id_number(tx_id: str) -> int:
    match = _ID_RE.fullmatch(tx_id)
    return int(match.group(1)) if match else 0


def parse_id(text: str) -> str:
    """'tx-12', 'TX-000012' → 'TX-000012'"""
    match = _ID_RE.fullmatch(text.strip().upper())
    if not match:
        raise ValidationError(
            f"id 형식이 올바르지 않습니다: {text!r}",
            "id는 TX-000001 형식입니다. list나 search로 id를 확인하세요.",
        )
    return format_id(int(match.group(1)))


# ---------------------------------------------------------------- 입력값 검증


def parse_date(text: str) -> str:
    value = text.strip()
    if not _DATE_RE.fullmatch(value):
        raise ValidationError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2026-11-15")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValidationError(
            f"존재하지 않는 날짜입니다: {value}",
            "월은 01~12, 일은 그 달의 마지막 날까지만 쓸 수 있습니다.",
        ) from None
    return value


def parse_month(text: str) -> str:
    value = text.strip()
    if not _MONTH_RE.fullmatch(value) or not 1 <= int(value[5:7]) <= 12:
        raise ValidationError(f"월 형식이 올바르지 않습니다 (YYYY-MM): {text!r}", "예: 2026-11")
    return value


def parse_type(text: str) -> TxType:
    value = text.strip().lower()
    if value not in TX_TYPES:
        raise ValidationError(
            f"허용되지 않은 타입입니다: {text!r}",
            "income(수입) 또는 expense(지출) 중 하나를 입력하세요.",
        )
    return cast(TxType, value)


def parse_amount(text: str) -> int:
    value = text.strip().replace(",", "")
    if not _AMOUNT_RE.fullmatch(value) or int(value) <= 0:
        raise ValidationError(
            f"금액은 양수 정수여야 합니다: {text!r}",
            "0보다 큰 숫자만 입력하세요 (원 단위). 예: 15000",
        )
    return int(value)


def parse_category_name(text: str) -> str:
    value = text.strip()
    if not value:
        raise ValidationError("카테고리 이름이 비어 있습니다.", "예: food")
    if len(value) > 20 or "," in value or "\n" in value:
        raise ValidationError(
            f"카테고리 이름으로 쓸 수 없습니다: {text!r}",
            "쉼표 없이 20자 이내로 입력하세요.",
        )
    return value


def parse_memo(text: str) -> str:
    value = " ".join(text.split())  # 줄바꿈·연속 공백을 공백 하나로
    if len(value) > 100:
        raise ValidationError("메모는 100자까지 입력할 수 있습니다.", "메모를 줄여서 다시 입력하세요.")
    return value


def parse_tags(text: str) -> tuple[str, ...]:
    """'meal, lunch,,meal' → ('meal', 'lunch'). 빈 값과 중복은 버린다."""
    tags: list[str] = []
    for raw in text.split(","):
        tag = raw.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tuple(tags)
