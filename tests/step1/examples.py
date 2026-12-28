"""One good example of each form. Made up, not from an incident."""

NOW = "2026-01-05T10:00:00Z"

ALERT = {"service": "checkout", "symptom": "5xx error rate above 5%", "started_at": NOW, "severity": "P1"}
ALARM = {"incident": "INC-900", "alerts": [ALERT]}
CASE = {"number": 1, "alarm": ALARM, "state": "waiting", "created_at": NOW}
RECEIPT = {
    "number": 1, "case": 1, "run": 1, "tool": "read_number", "question": "How many checkout requests failed?",
    "sources": ["metrics.csv"], "fields": ["error_rate"], "value": 0.45, "normal": 0.001,
    "file": "metrics.csv", "lines": [12, 13], "data_from": NOW, "data_to": NOW, "read_at": NOW,
}
CAUSE = {
    "sentence": "The new version cut the connections", "family": "config regression", "change": "abc1234",
    "receipts_for": [1], "receipts_against": [], "certainty": "proven", "link_only_in_code": None,
}
CLAIM = {"text": "45% of checkout requests failed", "receipts": [1]}
REPORT = {
    "noticed": [CLAIM], "happened": [CLAIM], "how_bad": [CLAIM], "how_we_know": [CLAIM], "not_the_cause": [CLAIM],
    "not_checked": ["the archive"],
    "first_action": {"kind": "go back", "target": "abc1234", "check_before": ["Is another release running?"]},
    "call": ["Sam Example"], "warnings": [],
}
STEP = {"case": 1, "number": 1, "kind": "measure", "at": NOW, "seconds": 0.4, "tokens": 0, "usd": 0}
