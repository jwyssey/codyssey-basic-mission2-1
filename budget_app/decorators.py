"""공통 관심사 데코레이터.

- handle_errors: 예외 → "[오류] 원인 / [힌트] 해결 방법" 출력 + 종료 코드 (스택트레이스는 화면에 보이지 않음)
- log_execution: 명령 이름, 성공/실패, 걸린 시간(ms)을 로그 파일(<data-dir>/app.log)에 기록

명령 함수(cli.py의 cmd_*)에는 "무엇을 하는지"만 남기고,
오류 출력·로그·시간 측정처럼 모든 명령에 똑같이 필요한 코드는 여기 한 곳에 둔다.
"""

from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from .errors import AppError

P = ParamSpec("P")
R = TypeVar("R")

logger = logging.getLogger("budget_app")
# 로그 파일이 아직 연결되지 않았을 때 logging이 경고를 화면(stderr)에 찍지 않도록 막아 둔다.
logger.addHandler(logging.NullHandler())
logger.propagate = False


def print_error(message: str, hint: str = "") -> None:
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외를 사용자용 메시지와 0이 아닌 종료 코드로 바꾼다.

    - AppError(예상한 오류): 원인 + 힌트를 출력하고 오류 종류별 종료 코드를 돌려준다.
    - KeyboardInterrupt(Ctrl+C): 중단 안내 후 130.
    - 그 밖의 예외(예상 못한 버그): 한 줄 요약만 보여 주고, 스택트레이스는 로그 파일에만 남긴다.
    """

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as e:
            print_error(e.message, e.hint)
            return e.exit_code
        except KeyboardInterrupt:
            print("\n[중단] 실행을 취소했습니다. 저장되지 않은 입력은 버려졌습니다.", file=sys.stderr)
            return 130
        except Exception as e:  # 마지막 안전망
            logger.exception("예상하지 못한 오류")
            print_error(
                f"예상하지 못한 오류가 발생했습니다 ({type(e).__name__}: {e})",
                "같은 명령을 다시 실행해 보고, 계속되면 데이터 폴더의 app.log를 확인하세요.",
            )
            return 1

    return wrapper


def log_execution(func: Callable[P, R]) -> Callable[P, R]:
    """함수 실행 결과와 걸린 시간을 로그에 남긴다. 함수의 인자와 반환값은 바꾸지 않는다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        try:
            result = func(*args, **kwargs)
        except BaseException as e:
            elapsed = (time.perf_counter() - start) * 1000
            logger.warning("%s 실패 (%.1fms) %s: %s", func.__name__, elapsed, type(e).__name__, e)
            raise
        elapsed = (time.perf_counter() - start) * 1000
        logger.info("%s 성공 (%.1fms)", func.__name__, elapsed)
        return result

    return wrapper
