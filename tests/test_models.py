import unittest

from budget_app.errors import ValidationError
from budget_app.models import (
    Transaction,
    TransactionPatch,
    parse_amount,
    parse_date,
    parse_month,
    parse_tags,
    parse_type,
)


class ParseTest(unittest.TestCase):
    def test_date(self) -> None:
        self.assertEqual(parse_date(" 2026-11-15 "), "2026-11-15")
        for bad in ["2026/11/15", "2026-1-5", "2026-13-01", "2026-02-30", ""]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_date(bad)

    def test_month(self) -> None:
        self.assertEqual(parse_month("2026-11"), "2026-11")
        for bad in ["2026-13", "2026-00", "2026-1", "202611"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_month(bad)

    def test_amount(self) -> None:
        self.assertEqual(parse_amount("15000"), 15000)
        self.assertEqual(parse_amount("15,000"), 15000)
        for bad in ["0", "-5", "1.5", "abc", ""]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_amount(bad)

    def test_type(self) -> None:
        self.assertEqual(parse_type("Expense"), "expense")
        with self.assertRaises(ValidationError):
            parse_type("spend")

    def test_tags(self) -> None:
        self.assertEqual(parse_tags("meal, lunch,,meal"), ("meal", "lunch"))
        self.assertEqual(parse_tags(""), ())


class TransactionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tx = Transaction(
            id="TX-000001", type="expense", date="2026-11-15", amount=15000,
            category="food", memo="점심", tags=("meal",),
        )

    def test_dict_round_trip(self) -> None:
        self.assertEqual(Transaction.from_dict(self.tx.to_dict()), self.tx)

    def test_from_dict_rejects_bad_values(self) -> None:
        for key, value in [("amount", -1), ("amount", "15000"), ("type", "spend"), ("id", "1")]:
            data = self.tx.to_dict() | {key: value}
            with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                Transaction.from_dict(data)

    def test_patch_changes_only_given_fields(self) -> None:
        updated = TransactionPatch(amount=12000, memo="").apply(self.tx)
        self.assertEqual(updated.amount, 12000)
        self.assertEqual(updated.memo, "")
        self.assertEqual(updated.tags, ("meal",))
        self.assertEqual(updated.date, self.tx.date)
        self.assertTrue(TransactionPatch().is_empty())


if __name__ == "__main__":
    unittest.main()
