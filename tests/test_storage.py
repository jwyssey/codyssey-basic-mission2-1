import tempfile
import types
import unittest
from dataclasses import replace
from pathlib import Path

from budget_app.errors import NotFoundError, StorageError
from budget_app.models import Budget, Transaction, TransactionInput
from budget_app.storage import DEFAULT_CATEGORIES, BudgetStore, CategoryStore, TransactionRepository


def item(date: str = "2026-11-15", amount: int = 1000, category: str = "food") -> TransactionInput:
    return TransactionInput(type="expense", date=date, amount=amount, category=category)


class TransactionRepositoryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.repo = TransactionRepository(self.data_dir)
        self.repo.ensure_exists()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def leftover_temp_files(self) -> list[Path]:
        return list(self.data_dir.glob(".*.tmp"))

    def test_ids_are_sequential_and_data_survives_restart(self) -> None:
        created = self.repo.add_many([item(), item(amount=2000)])
        self.assertEqual([tx.id for tx in created], ["TX-000001", "TX-000002"])

        reopened = TransactionRepository(self.data_dir)  # 프로그램을 다시 실행한 것과 같음
        self.assertEqual(list(reopened), created)
        self.assertEqual(reopened.next_id(), "TX-000003")

    def test_iteration_is_a_generator(self) -> None:
        self.repo.add(item())
        self.assertIsInstance(iter(self.repo), types.GeneratorType)

    def test_update_and_delete(self) -> None:
        a, b = self.repo.add_many([item(), item(amount=2000)])
        updated = self.repo.update(a.id, lambda tx: replace(tx, amount=5))
        self.assertEqual(updated.amount, 5)
        self.assertEqual(self.repo.delete(b.id), b)
        self.assertEqual([tx.id for tx in self.repo], [a.id])
        self.assertEqual(self.leftover_temp_files(), [])

    def test_missing_id_leaves_file_untouched(self) -> None:
        self.repo.add(item())
        before = self.repo.path.read_bytes()
        with self.assertRaises(NotFoundError):
            self.repo.delete("TX-000999")
        with self.assertRaises(NotFoundError):
            self.repo.update("TX-000999", lambda tx: tx)
        self.assertEqual(self.repo.path.read_bytes(), before)
        self.assertEqual(self.leftover_temp_files(), [])

    def test_failure_while_rewriting_keeps_original(self) -> None:
        self.repo.add_many([item(), item(), item()])
        before = self.repo.path.read_bytes()

        def crash(tx: Transaction) -> Transaction:
            raise RuntimeError("새 파일을 쓰는 도중 실패")

        with self.assertRaises(RuntimeError):
            self.repo.update("TX-000002", crash)
        self.assertEqual(self.repo.path.read_bytes(), before)
        self.assertEqual(self.leftover_temp_files(), [])

    def test_broken_line_is_reported_with_line_number(self) -> None:
        self.repo.add(item())
        with self.repo.path.open("a", encoding="utf-8") as f:
            f.write("{broken\n")
        with self.assertRaises(StorageError) as ctx:
            list(self.repo)
        self.assertIn("2번째 줄", ctx.exception.message)


class CategoryAndBudgetStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_default_categories_on_first_run(self) -> None:
        store = CategoryStore(self.data_dir)
        self.assertTrue(store.ensure_initialized())
        self.assertEqual(store.names(), list(DEFAULT_CATEGORIES))
        self.assertFalse(store.ensure_initialized())  # 두 번째 실행에서는 그대로

    def test_category_add_remove(self) -> None:
        store = CategoryStore(self.data_dir)
        store.ensure_initialized()
        store.add("cafe")
        self.assertTrue(CategoryStore(self.data_dir).exists("cafe"))
        store.remove("cafe")
        self.assertFalse(store.exists("cafe"))

    def test_budget_set_replaces_same_month(self) -> None:
        store = BudgetStore(self.data_dir)
        store.ensure_exists()
        self.assertIsNone(store.set(Budget("2026-11", 300000)))
        self.assertEqual(store.set(Budget("2026-11", 500000)), Budget("2026-11", 300000))
        store.set(Budget("2026-10", 400000))
        reopened = BudgetStore(self.data_dir)
        self.assertEqual(list(reopened), [Budget("2026-10", 400000), Budget("2026-11", 500000)])


if __name__ == "__main__":
    unittest.main()
