import tempfile
import unittest
from pathlib import Path

from budget_app.errors import NotFoundError, ValidationError
from budget_app.models import TransactionInput, TransactionPatch, TxType
from budget_app.services import BudgetService, CategoryService, SearchFilter, TransactionService
from budget_app.storage import BudgetStore, CategoryStore, TransactionRepository

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def item(date: str, tx_type: TxType, category: str, amount: int, memo: str = "", tags: tuple[str, ...] = ()) -> TransactionInput:
    return TransactionInput(type=tx_type, date=date, amount=amount, category=category, memo=memo, tags=tags)


class ServiceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.repo = TransactionRepository(self.data_dir)
        self.repo.ensure_exists()
        self.category_store = CategoryStore(self.data_dir)
        self.category_store.ensure_initialized()
        self.budget_store = BudgetStore(self.data_dir)
        self.budget_store.ensure_exists()
        self.transactions = TransactionService(self.repo, self.category_store)
        self.categories = CategoryService(self.category_store, self.repo)
        self.budgets = BudgetService(self.budget_store, self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class TransactionServiceTest(ServiceTestCase):
    def setUp(self) -> None:
        super().setUp()
        for x in [
            item("2026-11-12", "expense", "transport", 20000),
            item("2026-11-15", "expense", "food", 15000, "점심", ("meal",)),
            item("2026-10-30", "expense", "food", 9000, "저녁", ("meal",)),
            item("2026-11-14", "income", "salary", 300000),
            item("2026-11-15", "expense", "shopping", 30000, "니트"),
        ]:
            self.transactions.add(x)

    def test_add_requires_registered_category(self) -> None:
        with self.assertRaises(ValidationError):
            self.transactions.add(item("2026-11-01", "expense", "game", 1000))

    def test_recent_is_latest_first(self) -> None:
        ids = [tx.id for tx in self.transactions.recent(limit=3)]
        # 날짜가 같은 11-15 두 건은 나중에 등록한 TX-000005가 먼저
        self.assertEqual(ids, ["TX-000005", "TX-000002", "TX-000004"])

    def test_search_conditions(self) -> None:
        def ids(**kwargs):
            return [tx.id for tx in self.transactions.search(SearchFilter(**kwargs))]

        self.assertEqual(ids(date_from="2026-11-13", date_to="2026-11-14"), ["TX-000004"])
        self.assertEqual(ids(category="food"), ["TX-000002", "TX-000003"])
        self.assertEqual(ids(type="income"), ["TX-000004"])
        self.assertEqual(ids(keyword="점심"), ["TX-000002"])
        self.assertEqual(ids(tag="MEAL"), ["TX-000002", "TX-000003"])

    def test_update_checks_category_and_missing_id(self) -> None:
        with self.assertRaises(ValidationError):
            self.transactions.update("TX-000001", TransactionPatch(category="game"))
        with self.assertRaises(NotFoundError):
            self.transactions.update("TX-000099", TransactionPatch(amount=1))
        before, after = self.transactions.update("TX-000001", TransactionPatch(amount=25000))
        self.assertEqual((before.amount, after.amount), (20000, 25000))

    def test_summary_with_budget(self) -> None:
        self.budgets.set("2026-11", 60000)
        s = self.budgets.summarize("2026-11", top=2)
        self.assertEqual((s.income, s.expense, s.balance), (300000, 65000, 235000))
        self.assertEqual(s.top_expenses, [("shopping", 30000), ("transport", 20000)])
        self.assertAlmostEqual(s.usage_rate or 0, 108.333, places=2)
        self.assertEqual(s.over_budget, 5000)

    def test_summary_without_data(self) -> None:
        s = self.budgets.summarize("2026-12")
        self.assertEqual((s.count, s.budget, s.usage_rate), (0, None, None))


class CategoryServiceTest(ServiceTestCase):
    def test_remove_in_use_category(self) -> None:
        self.transactions.add(item("2026-11-01", "expense", "food", 1000))
        with self.assertRaises(ValidationError):
            self.categories.remove("food")  # 사용 중 → 막힘
        self.assertTrue(self.category_store.exists("food"))

        moved = self.categories.remove("food", replace_with="etc")
        self.assertEqual(moved, 1)
        self.assertFalse(self.category_store.exists("food"))
        self.assertEqual([tx.category for tx in self.repo], ["etc"])

    def test_add_duplicate_and_remove_unknown(self) -> None:
        with self.assertRaises(ValidationError):
            self.categories.add("food")
        with self.assertRaises(NotFoundError):
            self.categories.remove("nothing")


class CsvTest(ServiceTestCase):
    def test_import_sample(self) -> None:
        report = self.transactions.import_csv(SAMPLES / "import_sample.csv")
        self.assertEqual((len(report.imported), len(report.skipped)), (15, 0))
        self.assertEqual(report.imported[10].memo, "카페, 디저트")  # 따옴표 안의 쉼표

    def test_import_partial_success_reports_line_numbers(self) -> None:
        report = self.transactions.import_csv(SAMPLES / "import_broken.csv")
        self.assertEqual([tx.memo for tx in report.imported], ["편의점 도시락", "버스"])
        self.assertEqual([line for line, _ in report.skipped], [3, 4, 5, 6, 7, 8])
        self.assertEqual(len(list(self.repo)), 2)

    def test_import_strict_keeps_nothing(self) -> None:
        report = self.transactions.import_csv(SAMPLES / "import_broken.csv", strict=True)
        self.assertTrue(report.rolled_back)
        self.assertEqual(list(self.repo), [])

    def test_export_then_import_round_trip(self) -> None:
        self.transactions.import_csv(SAMPLES / "import_sample.csv")
        out = self.data_dir / "nov.csv"
        count = self.transactions.export_csv(out, SearchFilter(month="2026-11"))
        self.assertEqual(count, 9)
        self.assertTrue(out.read_text(encoding="utf-8").startswith("date,type,category,amount,memo,tags\n"))

        before = [(tx.date, tx.amount, tx.memo, tx.tags) for tx in self.repo if tx.month == "2026-11"]
        report = self.transactions.import_csv(out)
        after = [(tx.date, tx.amount, tx.memo, tx.tags) for tx in report.imported]
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
