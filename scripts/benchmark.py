"""거래가 많아졌을 때 어느 작업이 느려지는지 재 보는 스크립트.

임시 폴더에 거래 N건(기본 100,000건)을 만들고, 명령별로 걸린 시간과
파이썬 객체가 차지한 최대 메모리(tracemalloc)를 출력한다.

    python scripts/benchmark.py            # 100,000건
    python scripts/benchmark.py 20000      # 건수 지정
"""

from __future__ import annotations

import random
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from budget_app.models import TransactionInput, TransactionPatch
from budget_app.services import BudgetService, SearchFilter, TransactionService
from budget_app.storage import BudgetStore, CategoryStore, TransactionRepository


def measure(label: str, work: Callable[[], object]) -> None:
    """한 번은 시간만 재고, 한 번 더 실행해서 메모리를 잰다 (tracemalloc을 켜면 느려지기 때문)."""
    start = time.perf_counter()
    work()
    elapsed = time.perf_counter() - start
    tracemalloc.start()
    work()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{elapsed * 1000:>8.0f} ms  {peak / 1024 / 1024:>6.2f} MB  {label}")


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
    rng = random.Random(0)
    categories = ["food", "transport", "rent", "shopping", "etc"]
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = Path(tmp)
        repo = TransactionRepository(data_dir)
        repo.ensure_exists()
        category_store = CategoryStore(data_dir)
        category_store.ensure_initialized()
        budget_store = BudgetStore(data_dir)
        budget_store.ensure_exists()
        service = TransactionService(repo, category_store)
        budgets = BudgetService(budget_store, repo)

        items = [
            TransactionInput(
                type="expense",
                date=f"{rng.randint(2020, 2026)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                amount=rng.randint(1, 100) * 1000,
                category=rng.choice(categories),
                memo=rng.choice(["점심", "저녁", "커피", "버스", "책"]),
            )
            for _ in range(count)
        ]
        repo.add_many(items)
        size_mb = repo.path.stat().st_size / 1024 / 1024
        print(f"transactions.jsonl: {count:,}건, {size_mb:.1f} MB\n")
        print("    시간  최대 메모리  작업")
        to_delete = iter(["TX-000002", "TX-000003"])

        measure("list --limit 10", lambda: service.recent(10))
        measure("search --category food --q 점심", lambda: service.search(SearchFilter(category="food", keyword="점심")))
        measure("summary --month 2026-11", lambda: budgets.summarize("2026-11"))
        measure("add (다음 id 찾기 + 한 줄 추가)", lambda: service.add(items[0]))
        measure("update --id (파일 전체 다시 쓰기)", lambda: service.update("TX-000001", TransactionPatch(amount=1)))
        measure("delete --id (파일 전체 다시 쓰기)", lambda: service.delete(next(to_delete)))
        measure("비교: 파일 전체를 리스트로 읽기", lambda: list(repo))


if __name__ == "__main__":
    main()
