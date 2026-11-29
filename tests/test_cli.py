"""실제로 python -m budget_app을 실행해서 출력과 종료 코드를 확인한다."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
COMMANDS = [
    [], ["add"], ["list"], ["search"], ["summary"], ["budget"], ["budget", "set"], ["budget", "list"],
    ["category"], ["category", "add"], ["category", "list"], ["category", "remove"],
    ["update"], ["delete"], ["import"], ["export"],
]


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_app(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        env = os.environ | {"PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
        result = subprocess.run(
            [sys.executable, "-m", "budget_app", "--data-dir", str(self.data_dir), *args],
            input=stdin, capture_output=True, text=True, encoding="utf-8", env=env, cwd=self._tmp.name,
        )
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        return result

    def test_every_command_has_help(self) -> None:
        for command in COMMANDS:
            with self.subTest(command=command):
                result = self.run_app(*command, "--help")
                self.assertEqual(result.returncode, 0)
                self.assertIn("--help", result.stdout)

    def test_add_retries_invalid_input_and_data_survives_restart(self) -> None:
        answers = "2026-13-40\n2026-11-15\nspend\nexpense\ngame\nfood\n-5\n15000\n점심\nmeal\n"
        result = self.run_app("add", stdin=answers)
        self.assertEqual(result.returncode, 0)
        self.assertIn("[저장 완료] id=TX-000001", result.stdout)
        self.assertEqual(result.stderr.count("[오류]"), 4)  # 날짜, 타입, 카테고리, 금액
        self.assertIn("[힌트]", result.stderr)

        listed = self.run_app("list")  # 새 프로세스 = 재실행
        self.assertIn("TX-000001 | 2026-11-15 | expense | food | 15,000 | 점심 | #meal", listed.stdout)

    def test_add_stops_when_input_ends(self) -> None:
        result = self.run_app("add", stdin="2026-11-15\n")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.run_app("list").stdout, "")

    def test_budget_summary_and_warning(self) -> None:
        self.run_app("import", "--from", str(SAMPLES / "import_sample.csv"))
        self.assertEqual(self.run_app("budget", "set", "--month", "2026-11", "--amount", "150000").returncode, 0)
        result = self.run_app("summary", "--month", "2026-11", "--top", "2")
        self.assertIn("총 지출: 179,500원", result.stdout)
        self.assertIn("사용률 119.7%", result.stdout)
        self.assertIn("[경고] 예산을 29,500원 초과했습니다!", result.stdout)
        self.assertIn("1) shopping 84,000원", result.stdout)

        empty = self.run_app("summary", "--month", "2026-12")
        self.assertEqual(empty.returncode, 0)
        self.assertIn("데이터 없음", empty.stdout)

    def test_error_exit_codes(self) -> None:
        self.run_app("import", "--from", str(SAMPLES / "import_sample.csv"))
        cases = [
            (["summary", "--month", "2026-13"], 1),  # 입력값 오류
            (["category", "remove", "--name", "food"], 1),  # 사용 중인 카테고리
            (["budget", "set", "--month", "2026-11", "--amount", "-1"], 1),
            (["import", "--from", str(SAMPLES / "import_broken.csv"), "--strict"], 1),
            (["export", "--out", "x.csv"], 2),  # 조건 없음
            (["list", "--limit", "abc"], 2),  # 옵션 형식 오류
            (["update", "--id", "TX-000001"], 2),  # 바꿀 항목 없음
            (["update", "--id", "TX-999999", "--amount", "1"], 3),  # 없는 id
            (["delete", "--id", "TX-999999"], 3),
            (["import", "--from", "no_such_file.csv"], 4),  # 파일 오류
        ]
        for args, code in cases:
            with self.subTest(args=args):
                result = self.run_app(*args)
                self.assertEqual(result.returncode, code)
                self.assertIn("[오류]", result.stderr)
                self.assertIn("[힌트]", result.stderr)

    def test_broken_data_file_is_reported(self) -> None:
        self.run_app("list")
        (self.data_dir / "transactions.jsonl").write_text('{"id": "TX-000001"\n', encoding="utf-8")
        result = self.run_app("list")
        self.assertEqual(result.returncode, 4)
        self.assertIn("transactions.jsonl 1번째 줄", result.stderr)

    def test_import_partial_success(self) -> None:
        result = self.run_app("import", "--from", str(SAMPLES / "import_broken.csv"))
        self.assertEqual(result.returncode, 0)
        self.assertIn("[부분 완료] imported=2, skipped=6", result.stdout)
        self.assertIn("3행: date:", result.stdout)

    def test_update_delete_and_export(self) -> None:
        self.run_app("import", "--from", str(SAMPLES / "import_sample.csv"))
        result = self.run_app("update", "--id", "TX-000002", "--amount", "9000", "--tags", "")
        self.assertEqual(result.returncode, 0)
        self.assertIn("변경 후: TX-000002 | 2026-10-03 | expense | food | 9,000 | 학식", result.stdout)
        self.assertEqual(self.run_app("delete", "--id", "TX-000002").returncode, 0)
        self.assertNotIn("TX-000002", self.run_app("search", "--category", "food").stdout)

        out = Path(self._tmp.name) / "oct.csv"
        result = self.run_app("export", "--out", str(out), "--from", "2026-10-01", "--to", "2026-10-31")
        self.assertIn("(5 records)", result.stdout)
        self.assertEqual(len(out.read_text(encoding="utf-8").splitlines()), 6)  # 헤더 + 5행


if __name__ == "__main__":
    unittest.main()
