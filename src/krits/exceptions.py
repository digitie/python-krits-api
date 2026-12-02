"""조회 실패와 정상 빈 결과를 구분하는 공개 예외."""


class KritsError(Exception):
    """라이브러리 오류의 공통 기반."""


class KritsClosedError(KritsError):
    """종료된 클라이언트의 재사용."""


class KritsAccessError(KritsError):
    """로그인 이동 또는 공개 접근 거부."""


class KritsRateLimitError(KritsError):
    """공급자의 호출 제한 응답."""


class KritsNetworkError(KritsError):
    """브라우저 시작·통신·시간 제한·자원 정리 실패."""


class KritsSchemaError(KritsError):
    """공개 화면이나 응답 구조가 기대한 계약과 다름."""


class KritsSchemaDriftError(KritsSchemaError):
    """원천 형식 변경: 모델 필드가 읽는 키가 응답(또는 DOM 목록)의 모든 행에서 사라짐.

    `endpoint`, `missing_fields`(모델 필드 → 원천 키), `unexpected_keys`(처음 보는 키 일부)를 싣는다.
    값은 담지 않는다. 일부 행에만 없는 키는 희소 필드로 보고 실패시키지 않는다.
    """

    def __init__(self, endpoint: str, missing_fields: dict[str, tuple[str, ...]],
                 unexpected_keys: tuple[str, ...] = (), *, unverified_fields: tuple[str, ...] = ()) -> None:
        missing = "; ".join(f"{name}({'|'.join(keys)})" + ("[미검증]" if name in unverified_fields else "")
                            for name, keys in missing_fields.items())
        message = f"{endpoint}: 원천 응답에서 필드가 사라졌습니다 — {missing}"
        if unexpected_keys:
            message += f" / 처음 보는 키: {', '.join(unexpected_keys)}"
        super().__init__(message)
        self.endpoint = endpoint
        self.missing_fields = missing_fields
        self.unexpected_keys = unexpected_keys
        #: 실제 조회로 충분히 확인하지 못한 필드(표가 틀렸을 수 있음). 이것만 사라지면 경고다.
        self.unverified_fields = unverified_fields


class KritsSchemaDriftWarning(UserWarning):
    """`schema_drift="warn"`이거나 미검증 필드만 사라졌을 때 형식 변경을 알리는 경고."""


class KritsProviderError(KritsError):
    """공개 웹 응답이 명시적으로 제공자 처리 실패를 보고함."""


class KritsIntegrityError(KritsError):
    """다운로드·보관본·manifest의 크기 또는 무결성 검증 실패."""
