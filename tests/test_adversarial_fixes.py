"""적대적 리뷰 P2 수정 회귀 테스트."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from typing import Any

import pytest

from krits._browser import BrowserSession
from krits._cache import RequestCache
from krits._ratelimit import AsyncTokenBucket
from krits.exceptions import KritsIntegrityError
from krits.formats import FileLimits, read_csv
from krits.models import FileAttachment
from krits.s3 import S3Config, S3Store
from krits.storage import FileStore


async def test_read_csv_respects_raised_max_field_chars(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    big_field = "a" * 140_000
    payload = f"col1,col2\n{big_field},ok\n".encode("utf-8")
    temp = store._temporary()
    temp.write_bytes(payload)
    attachment = FileAttachment(
        "nodelink",
        "001",
        "1",
        "big.csv",
        "https://www.its.go.kr/opendata/nodelinkFileSDownload/DF_001/1",
        len(payload),
        {},
    )
    try:
        stored = store._publish(
            temp,
            attachment,
            hashlib.sha256(payload).hexdigest(),
            len(payload),
            "text/csv",
        )
    finally:
        temp.unlink(missing_ok=True)

    before_limit = csv.field_size_limit()
    table = await read_csv(
        store,
        stored,
        encoding="utf-8",
        limits=FileLimits(max_field_chars=150_000),
    )
    assert csv.field_size_limit() == before_limit
    assert table.rows[1][0] == big_field
    assert table.rows[1][1] == "ok"

    with pytest.raises(KritsIntegrityError):
        await read_csv(
            store,
            stored,
            encoding="utf-8",
            limits=FileLimits(max_field_chars=135_000),
        )
    assert csv.field_size_limit() == before_limit


@pytest.mark.parametrize("bad", ["10", None, object()])
def test_numeric_config_validators_raise_value_error(bad: Any) -> None:
    with pytest.raises(ValueError):
        BrowserSession(
            timeout=bad,
            max_rps=1.0,
            rate_limiter=None,
            browser_context=None,
            executable_path=None,
        )
    with pytest.raises(ValueError):
        RequestCache(ttl=bad, max_entries=10)
    with pytest.raises(ValueError):
        AsyncTokenBucket(max_rps=bad)
    if bad is not None:
        with pytest.raises(ValueError):
            AsyncTokenBucket(max_rps=1.0, capacity=bad)
    config = S3Config(
        endpoint_url="https://s3.example.com",
        bucket="test-bucket",
        access_key="ak",
        secret_key="sk",
    )
    with pytest.raises(ValueError):
        S3Store(config, timeout=bad)
