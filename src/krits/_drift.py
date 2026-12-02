"""원천 응답 형식 변경(schema drift) 감지.

필수 필드·DOM 선택자 누락은 이미 `KritsSchemaError`다. 그러나 선택 필드는 `_optional_text`·`_path`가
키 부재를 조용히 `None`·`()`로 바꾼다. 그래서 응답 단위로 "모델 필드가 읽는 키가 모든 행에서 하나도
없는지"를 본다. 값이 null인 것, 일부 행에만 없는 것, 새 키가 추가된 것은 정상이다. 처음 보는 키는
실패할 때 메시지에만 싣는다(최대 10개).

## 검증된 필드와 미검증 필드

- 검증(`SourceFields(verified=True)`): 실제 조회로 키가 온다는 것을 많은 행에서 확인한 필드. 사라지면
  클라이언트 모드(기본 `schema_drift="raise"`)를 따라 `KritsSchemaDriftError`를 낸다.
- 미검증(`verified=False` 또는 `unverified`에 든 필드): 표본이 몇 행뿐인 필드. 표가 틀렸을 수
  있으므로 사라져도 모드와 무관하게 `KritsSchemaDriftWarning` 경고만 낸다. 검증된 필드와 함께
  사라지면 예외 메시지에 `[미검증]`으로 실린다.

어떤 경우든 형식 변경을 찾으면 `krits` logger에 WARNING을 남긴다(키 이름만, 값 없음).

미검증 필드를 검증으로 올리는 법:

1. 키 없는 Chromium으로 여러 시각·도로·검색어에서 실제 응답을 떠 키가 모든 행에 오는지 본다.
2. 행 몇 개를 `tests/fixtures/`에 남기고 출처를 `tests/fixtures/README.md`에 적는다.
3. `parse.py`의 그 표에서 `verified=False`를 지운다. 실측과 다른 키는 파서와 표를 함께 맞추고,
   원천이 통째로 안 보내는 필드는 표에서 빼 `known_keys`로 옮긴다.
4. `tests/test_schema_drift.py`에 새 표본이 현재 표와 맞는다는 시험을 더한다.
"""

from __future__ import annotations

import logging
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from .exceptions import KritsSchemaDriftError, KritsSchemaDriftWarning

SchemaDriftMode = Literal["raise", "warn"]
SCHEMA_DRIFT_MODES: tuple[SchemaDriftMode, ...] = ("raise", "warn")

_MAX_UNEXPECTED_KEYS = 10
logger = logging.getLogger("krits")


@dataclass(frozen=True)
class SourceFields:
    """원천 하나의 모델 필드 → 원천 키 표. `known_keys`는 모델이 읽지 않는 알려진 키다."""

    fields: Mapping[str, tuple[str, ...]]
    verified: bool = True
    unverified: frozenset[str] = field(default_factory=frozenset)
    known_keys: frozenset[str] = field(default_factory=frozenset)

    def is_verified(self, name: str) -> bool:
        return self.verified and name not in self.unverified


def validate_schema_drift_mode(mode: str) -> SchemaDriftMode:
    if mode == "raise":
        return "raise"
    if mode == "warn":
        return "warn"
    raise ValueError(f"schema_drift는 {SCHEMA_DRIFT_MODES} 중 하나여야 합니다: {mode!r}")


def check_schema_drift(rows: Sequence[Mapping[str, Any]], spec: SourceFields, *, endpoint: str,
                       mode: SchemaDriftMode = "raise") -> None:
    """행이 1개 이상일 때 선언 필드의 키가 모든 행에서 없으면 형식 변경으로 본다."""
    if not rows:
        return
    present = {str(key) for row in rows for key in row}
    missing = {name: keys for name, keys in spec.fields.items() if not any(key in present for key in keys)}
    if not missing:
        return
    known = set(spec.known_keys).union(*spec.fields.values())
    unverified = tuple(name for name in missing if not spec.is_verified(name))
    error = KritsSchemaDriftError(endpoint, missing, tuple(sorted(present - known))[:_MAX_UNEXPECTED_KEYS],
                                  unverified_fields=unverified)
    logger.warning("%s", error)
    # 미검증 필드만 사라졌으면 표가 틀렸을 수 있으므로 모드와 무관하게 경고만 낸다.
    if mode == "warn" or len(unverified) == len(missing):
        warnings.warn(str(error), KritsSchemaDriftWarning, stacklevel=3)
        return
    raise error
