import json

from app.parsers.csv_parser import CSVParser
from app.parsers.json_parser import JSONParser


def test_json_array():
    payload = json.dumps([
        {
            "timestamp": "2026-11-29T10:30:00Z",
            "event_type": "authentication_failure",
            "username": "admin",
            "source_ip": "192.0.2.15",
            "hostname": "srv-01",
            "message": "bad password",
            "custom_field": "kept",
        }
    ]).encode()
    res = JSONParser().parse(payload, source_hostname=None)
    assert res.parsed_count == 1
    ev = res.events[0]
    assert ev.event_type == "authentication_failure"
    assert ev.attributes["custom_field"] == "kept"


def test_json_events_envelope():
    payload = json.dumps({
        "events": [
            {"timestamp": "2026-11-29T10:30:00Z", "event_type": "login"}
        ]
    }).encode()
    assert JSONParser().parse(payload, source_hostname=None).parsed_count == 1


def test_ndjson():
    payload = (
        b'{"timestamp":"2026-11-29T10:30:00Z","event_type":"login"}\n'
        b'{"timestamp":"2026-11-29T10:31:00Z","event_type":"logout"}\n'
    )
    res = JSONParser().parse(payload, source_hostname=None)
    assert res.parsed_count == 2


def test_json_missing_timestamp_rejected():
    payload = b'[{"event_type":"login"}]'
    res = JSONParser().parse(payload, source_hostname=None)
    assert res.parsed_count == 0
    assert res.skipped_count == 1


def test_csv_basic():
    payload = (
        b"timestamp,event_type,username,source_ip,hostname,message\n"
        b"2026-11-29T10:30:00Z,authentication_failure,admin,"
        b"192.0.2.15,srv-01,password rejected\n"
    )
    res = CSVParser().parse(payload, source_hostname=None)
    assert res.parsed_count == 1
    ev = res.events[0]
    assert ev.username == "admin"
    assert ev.source_ip == "192.0.2.15"


def test_csv_alias_columns_and_extra():
    payload = (
        b"time,type,user,ip,zone,extra_col\n"
        b"2026-11-29T10:30:00Z,login,admin,192.0.2.15,eu-west,keep-me\n"
    )
    res = CSVParser().parse(payload, source_hostname=None)
    ev = res.events[0]
    assert ev.event_type == "login"
    assert ev.username == "admin"
    assert ev.source_ip == "192.0.2.15"
    assert ev.attributes["extra_col"] == "keep-me"


def test_csv_missing_timestamp_row_skipped():
    payload = (
        b"timestamp,event_type\n"
        b"not-a-date,login\n"
    )
    res = CSVParser().parse(payload, source_hostname=None)
    assert res.parsed_count == 0
    assert res.skipped_count == 1