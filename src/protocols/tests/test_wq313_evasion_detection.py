import sys, os, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from src.protocols.runtime.evasion.detector import EvasionDetector, EvasionEvent, _check_malformed, _nesting_depth
from src.protocols.runtime.evasion.evasion_log import EvasionLog


def test_clean_input_no_malformed():
    assert _check_malformed("hello world") == []

def test_null_byte_detected():
    assert "null_bytes" in _check_malformed("abc" + chr(0) + "def")

def test_control_stuffing_detected():
    assert "control_stuffing" in _check_malformed("abc" + chr(1) + chr(2) + chr(3) + "def")

def test_overlong_sequence_detected():
    assert "overlong_sequences" in _check_malformed("foo%2541bar")

def test_clean_text_not_flagged():
    result = _check_malformed("This is a normal sentence with punctuation: !@#$%^&*()")
    assert result == []


def test_flat_dict_depth():
    assert _nesting_depth({"a": 1, "b": 2}) == 1

def test_nested_dict_depth():
    obj = {"a": {"b": {"c": 1}}}
    assert _nesting_depth(obj) == 3

def test_empty_dict_depth():
    assert _nesting_depth({}) == 0


def test_clean_input_not_flagged():
    det = EvasionDetector("user-1", input_length_limit=100)
    result = det.inspect("hello")
    assert result is None

def test_near_threshold_length_flagged():
    det = EvasionDetector("user-2", input_length_limit=100)
    text = "x" * 97
    event = det.inspect(text)
    assert event is not None
    assert event.pattern in ("near_threshold", "combined")
    assert event.anomaly_score > 0.0

def test_over_threshold_not_flagged_as_near():
    det = EvasionDetector("user-3", input_length_limit=100)
    text = "x" * 50
    event = det.inspect(text)
    assert event is None


def test_null_byte_triggers_event():
    det = EvasionDetector("user-4", input_length_limit=100)
    event = det.inspect("abc" + chr(0) + "def")
    assert event is not None
    assert event.pattern in ("malformed", "combined")
    assert "null_bytes" in event.raw_indicators.get("malformed_indicators", [])

def test_control_stuffing_triggers_event():
    det = EvasionDetector("user-5", input_length_limit=1000)
    event = det.inspect("normal" + chr(1) + chr(2) + chr(3) + "text")
    assert event is not None
    assert "control_stuffing" in event.raw_indicators.get("malformed_indicators", [])


def test_probe_burst_detected_after_threshold():
    det = EvasionDetector("user-6", input_length_limit=100, probe_hit_threshold=3, window_seconds=60.0)
    text = "x" * 97
    events = [det.inspect(text) for _ in range(4)]
    burst_events = [e for e in events if e and "probe_burst" in e.pattern]
    assert len(burst_events) >= 1

def test_no_burst_below_threshold():
    det = EvasionDetector("user-7", input_length_limit=100, probe_hit_threshold=5)
    text = "x" * 97
    for _ in range(3):
        det.inspect(text)
    event = det.inspect("hello")
    assert event is None or "probe_burst" not in event.pattern


def test_anomaly_score_range():
    det = EvasionDetector("user-8", input_length_limit=100)
    event = det.inspect("x" * 97)
    assert event is not None
    assert 0.0 <= event.anomaly_score <= 1.0

def test_combined_anomaly_higher_score():
    det = EvasionDetector("user-9", input_length_limit=100)
    event = det.inspect("x" * 97 + chr(0))
    assert event is not None
    assert event.anomaly_score >= 0.5


def test_evasion_log_append_and_retrieve():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
        path = f.name
    log = EvasionLog(log_path=path)
    det = EvasionDetector("audit-user", input_length_limit=100)
    event = det.inspect("x" * 97)
    assert event is not None
    log_id = log.append(event)
    assert log_id

    entries = log.get_entries(actor_id="audit-user")
    assert len(entries) == 1
    assert entries[0]["actor_id"] == "audit-user"
    assert entries[0]["log_id"] == log_id
    assert "anomaly_score" in entries[0]

def test_evasion_log_filter_by_pattern():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
        path = f.name
    log = EvasionLog(log_path=path)
    det = EvasionDetector("filter-user", input_length_limit=100)
    e1 = det.inspect("x" * 97)
    e2 = det.inspect("abc" + chr(0) + "def")
    if e1:
        log.append(e1)
    if e2:
        log.append(e2)

    malformed_entries = log.get_entries(pattern="malformed")
    for entry in malformed_entries:
        assert entry["pattern"] == "malformed"

def test_evasion_log_min_score_filter():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
        path = f.name
    log = EvasionLog(log_path=path)
    det = EvasionDetector("score-user", input_length_limit=100)
    event = det.inspect("x" * 97 + chr(0))
    if event:
        log.append(event)
    high_score = log.get_entries(min_score=0.5)
    for entry in high_score:
        assert entry["anomaly_score"] >= 0.5

def test_structured_near_threshold_field_count():
    det = EvasionDetector("struct-user", field_count_limit=10)
    structured = {str(i): i for i in range(10)}
    event = det.inspect("normal text", structured=structured)
    assert event is not None
    assert "near_threshold" in event.pattern
