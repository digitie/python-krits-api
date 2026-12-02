"""선택 필드 키가 응답 전체에서 사라지는 원천 형식 변경을 조용히 None으로 넘기지 않는다."""

import json
from pathlib import Path

import pytest

from krits import KritsSchemaDriftError, KritsSchemaError, Road
from krits.parse import check_schema_drift, parse_cctvs, parse_events, parse_traffic

FIXTURES = Path(__file__).parent / "fixtures"
FIELDS = {"message": ("msg",), "link": ("lnk",)}


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf8"))


def _links(payload):
    return [link for feature in payload["features"] for link in feature["properties"]["LINK_INFO"]]


def test_helper_accepts_empty_null_and_sparse_keys():
    check_schema_drift([], FIELDS, endpoint="op")
    check_schema_drift([{"msg": None, "lnk": ""}], FIELDS, endpoint="op")
    check_schema_drift([{"msg": "a", "lnk": "b"}, {"other": 1}], FIELDS, endpoint="op")


def test_helper_reports_missing_fields_and_new_keys_without_values():
    with pytest.raises(KritsSchemaDriftError) as caught:
        check_schema_drift([{"msg": "비밀", "lnk2": "L123"}], FIELDS, endpoint="op")
    error = caught.value
    assert isinstance(error, KritsSchemaError)
    assert (error.endpoint, error.missing_fields, error.unexpected_keys) == ("op", {"link": ("lnk",)}, ("lnk2",))
    assert "비밀" not in str(error) and "L123" not in str(error)


def test_helper_caps_unexpected_keys():
    with pytest.raises(KritsSchemaDriftError) as caught:
        check_schema_drift([{"msg": "a", **{f"k{i:02d}": i for i in range(30)}}], FIELDS, endpoint="op")
    assert len(caught.value.unexpected_keys) == 10


@pytest.mark.parametrize("kind,road_id", [("highway", "0010"), ("national", "0001")])
def test_actual_traffic_has_path_key_and_parses(kind, road_id):
    payload = fixture(f"traffic-{kind}.json")
    assert any("path" in link for link in _links(payload))
    result = parse_traffic(payload, Road(road_id, "1", "도로", kind), payload["drct"])
    assert any(link.path for section in result for link in section.links)


@pytest.mark.parametrize("kind,road_id", [("highway", "0010"), ("national", "0001")])
def test_traffic_path_key_missing_from_every_link_is_drift(kind, road_id):
    payload = fixture(f"traffic-{kind}.json")
    for link in _links(payload):
        if "path" in link:
            link["geometry"] = link.pop("path")
    with pytest.raises(KritsSchemaDriftError) as caught:
        parse_traffic(payload, Road(road_id, "1", "도로", kind), payload["drct"])
    assert caught.value.missing_fields == {"path": ("path",)}
    assert caught.value.unexpected_keys == ("geometry",)


def test_traffic_path_null_or_missing_in_some_links_is_normal():
    payload = fixture("traffic-highway.json")
    links = _links(payload)
    links[0]["path"] = None
    for link in links[1:]:
        link.pop("path", None)
    result = parse_traffic(payload, Road("0010", "1", "경부", "highway"), "1")
    assert all(link.path == () for section in result for link in section.links)


@pytest.mark.parametrize("group", ["HIGHWAY", "NATIONAL"])
def test_event_message_key_renamed_in_every_row_is_drift(group):
    payload = fixture("events.json")
    for feature in payload[group]["features"]:
        info = json.loads(feature["properties"]["INFO"])
        info["mssageCnV2"] = info.pop("mssageCn")
        feature["properties"]["INFO"] = json.dumps(info, ensure_ascii=False)
    with pytest.raises(KritsSchemaDriftError) as caught:
        parse_events(payload)
    assert caught.value.endpoint == f"/map/outbreak {group} INFO"
    assert caught.value.missing_fields == {"message": ("mssageCn",)}
    assert "mssageCnV2" in caught.value.unexpected_keys


def test_event_null_message_stays_none():
    result = parse_events(fixture("events.json"))
    assert result[-1].message is None


def test_cctv_link_key_renamed_is_drift_but_empty_search_is_not():
    rows = fixture("cctv.json")
    assert parse_cctvs([]) == ()
    assert len(parse_cctvs(rows)) == len(rows)
    for row in rows:
        row["stdLinkId"] = row.pop("linkId")
    with pytest.raises(KritsSchemaDriftError, match="link_id"):
        parse_cctvs(rows)
