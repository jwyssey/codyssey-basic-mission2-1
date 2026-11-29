"""docs/demo.md (실행 결과 기록)를 다시 만드는 스크립트.

새 임시 폴더에서 아래 시나리오의 명령을 실제로 실행하고,
터미널에 나온 그대로(프롬프트, 입력한 값, 오류 메시지)와 종료 코드를 마크다운으로 저장한다.

대화형 입력(add 등)이 터미널에서처럼 보이도록 가상 터미널(pty)에서 실행하므로 Linux/macOS 전용이다.

    python scripts/make_demo.py
"""

from __future__ import annotations

import os
import pty
import select
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "demo.md"
APP = "python -m budget_app"

# (설명, 명령, 대화형 입력)
Step = tuple[str, str, list[str]]
SCENARIO: list[tuple[str, list[Step]]] = [
    ("1. 도움말 (--help)", [
        ("모든 명령은 --help로 사용법을 볼 수 있습니다.", f"{APP} --help", []),
        ("", f"{APP} search --help", []),
        ("", f"{APP} update --help", []),
    ]),
    ("2. 첫 실행과 카테고리 관리 (category add/list/remove)", [
        ("저장 파일이 없으면 data/ 폴더에 3개 파일을 만들고, 카테고리가 비어 있으면 기본 카테고리를 등록합니다.",
         f"{APP} category list", []),
        ("category add는 이름을 대화형으로 입력받습니다.", f"{APP} category add", ["cafe"]),
        ("이미 있는 카테고리는 다시 추가할 수 없습니다.", f"{APP} category add --name food", []),
    ]),
    ("3. 거래 추가 (add) — 잘못된 값은 오류 + 힌트를 보여 주고 다시 묻습니다", [
        ("", f"{APP} add", ["2026-13-40", "2026-11-28", "spend", "expense", "game", "food", "-9000", "9000", "학식", "meal"]),
    ]),
    ("4. CSV 가져오기 (import)", [
        ("정상 CSV 15행", f"{APP} import --from samples/import_sample.csv", []),
        ("깨진 행이 섞인 CSV를 --strict로 가져오면 한 건도 반영하지 않습니다 (롤백).",
         f"{APP} import --from samples/import_broken.csv --strict", []),
        ("--strict 없이 가져오면 올바른 행만 반영하고(부분 성공) 건너뛴 행과 이유를 알려 줍니다.",
         f"{APP} import --from samples/import_broken.csv", []),
    ]),
    ("5. 목록 (list) — 최신순", [
        ("", f"{APP} list --limit 5", []),
    ]),
    ("6. 검색 (search) — 최신순", [
        ("기간 + 타입", f"{APP} search --from 2026-11-01 --to 2026-11-10 --type expense", []),
        ("카테고리 + 메모 키워드", f"{APP} search --category food --q 학식", []),
        ("태그", f"{APP} search --tag friends", []),
    ]),
    ("7. 예산과 월별 요약 (budget, summary)", [
        ("", f"{APP} budget set --month 2026-11 --amount 200000", []),
        ("", f"{APP} summary --month 2026-11 --top 3", []),
        ("지출을 추가해서 예산을 넘으면 add 직후에도 경고합니다.",
         f"{APP} add", ["2026-11-29", "expense", "etc", "12000", "동아리 회식", "club,friends"]),
        ("", f"{APP} summary --month 2026-11 --top 3", []),
        ("같은 달 예산을 다시 저장하면 바뀝니다.", f"{APP} budget set --month 2026-11 --amount 250000", []),
        ("", f"{APP} budget set --month 2026-10 --amount 150000", []),
        ("", f"{APP} budget list", []),
        ("", f"{APP} summary --month 2026-10", []),
        ("거래가 없는 달", f"{APP} summary --month 2026-12", []),
    ]),
    ("8. 수정 (update, 옵션 방식)과 삭제 (delete)", [
        ("지정한 항목만 바뀝니다.", f"{APP} update --id TX-000003 --amount 8000 --memo \"학식 할인\"", []),
        ("", f"{APP} update --id TX-000012 --category cafe", []),
        ("없는 id", f"{APP} update --id TX-000999 --amount 1000", []),
        ("", f"{APP} delete --id TX-000017", []),
        ("", f"{APP} delete --id TX-000017", []),
    ]),
    ("9. 사용 중인 카테고리 삭제", [
        ("거래가 쓰고 있으면 삭제를 막습니다.", f"{APP} category remove --name cafe", []),
        ("--replace로 대체 카테고리를 주면 거래를 옮긴 뒤 삭제합니다.",
         f"{APP} category remove --name cafe --replace food", []),
        ("", f"{APP} category list", []),
    ]),
    ("10. CSV 내보내기 (export)", [
        ("", f"{APP} export --out nov.csv --month 2026-11", []),
        ("", "cat nov.csv", []),
        ("", f"{APP} export --out oct.csv --from 2026-10-01 --to 2026-10-31", []),
        ("export한 파일은 같은 스키마라 그대로 다시 import할 수 있습니다 (다른 저장 폴더에 가져와 확인).",
         f"{APP} --data-dir copy_data import --from oct.csv", []),
        ("조건(--month 또는 --from/--to) 없이는 내보내지 않습니다.", f"{APP} export --out all.csv", []),
    ]),
    ("11. 재실행 후에도 남아 있는 저장 파일", [
        ("명령마다 새 프로세스로 실행되므로, 위의 모든 결과는 파일에서 다시 읽은 것입니다.", "ls data", []),
        ("", "head -n 3 data/transactions.jsonl", []),
        ("", "cat data/categories.jsonl", []),
        ("", "cat data/budgets.jsonl", []),
    ]),
    ("12. 오류 메시지와 종료 코드", [
        ("입력값 오류 → 1", f"{APP} summary --month 2026-13", []),
        ("옵션 사용법 오류 → 2", f"{APP} list --limit abc", []),
        ("", f"{APP} update --id TX-000001", []),
        ("파일 오류 → 4", f"{APP} import --from nothing.csv", []),
        ("저장 파일이 깨진 경우 (복사본에 깨진 줄을 넣어 확인) → 4",
         "cp -r data broken && echo '{깨진 줄' >> broken/transactions.jsonl && "
         f"{APP} --data-dir broken list", []),
        ("입력 도중 끝남(EOF) → 2", f"echo 2026-11-30 | {APP} add", []),
    ]),
    ("13. 실행 로그 (log_execution 데코레이터)", [
        ("명령마다 성공/실패와 걸린 시간이 data/app.log에 남습니다. 화면에는 보이지 않습니다.",
         "tail -n 6 data/app.log", []),
    ]),
]


def run_in_pty(command: str, inputs: list[str], cwd: Path, env: dict[str, str]) -> tuple[str, int]:
    """가상 터미널에서 명령을 실행한다. 프롬프트(': ')가 뜨면 다음 입력을 보낸다."""
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(cwd)
        os.execvpe("bash", ["bash", "-c", command], env)
    output = bytearray()
    pending = list(inputs)
    while True:
        ready, _, _ = select.select([fd], [], [], 0.4)
        if ready:
            try:
                data = os.read(fd, 4096)
            except OSError:  # 자식 프로세스가 끝나면 EIO
                break
            if not data:
                break
            output += data
        elif pending and output.endswith(b": "):
            os.write(fd, (pending.pop(0) + "\n").encode("utf-8"))
    _, status = os.waitpid(pid, 0)
    os.close(fd)
    text = output.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return text.rstrip("\n"), os.waitstatus_to_exitcode(status)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        shutil.copytree(ROOT / "samples", cwd / "samples")
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8", LANG="C.UTF-8")
        lines = [
            "# 실행 결과",
            "",
            "빈 폴더에서 아래 명령을 차례로 실행한 실제 터미널 출력입니다.",
            "대화형 입력(add 등)은 사용자가 입력한 값까지 그대로 보입니다. 각 명령 아래에 종료 코드를 적었습니다.",
            "",
            "이 문서는 `python scripts/make_demo.py`로 다시 만들 수 있습니다.",
            "",
        ]
        for title, steps in SCENARIO:
            lines += [f"## {title}", ""]
            for description, command, inputs in steps:
                output, code = run_in_pty(command, inputs, cwd, env)
                if description:
                    lines += [description, ""]
                lines += ["```text", f"$ {command}"]
                if output:
                    lines.append(output)
                lines += ["```", "", f"종료 코드: `{code}`", ""]
                print(f"[{code}] {command}")
        OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"saved: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
