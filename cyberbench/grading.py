"""Deterministic scoring. This file also runs alone in the Harbor verifier."""

import json
from pathlib import Path

MAX_BYTES = 256 * 1024


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def string_set(items):
    if not isinstance(items, list) or not all(
        isinstance(s, str) and s and s == s.strip() for s in items
    ):
        raise ValueError("expected a list of nonblank strings without outer spaces")
    if len(set(items)) != len(items):
        raise ValueError("duplicate list item")
    return set(items)


def read_report(path):
    """Treat absent and malformed agent output as a failed submission."""
    try:
        if path.is_symlink() or not path.is_file():
            return {}, "missing or non-regular report"
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return {}, "report exceeds 256 KiB"
        report = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(report, dict):
            return {}, "expected a JSON object"
        return report, None
    except (ValueError, RecursionError):
        return {}, "invalid UTF-8, invalid JSON or duplicate object key"


def grade_field(spec, entry):
    try:
        if not isinstance(entry, dict) or set(entry) != {"answer", "evidence"}:
            raise ValueError("expected answer and evidence arrays")
        answers = string_set(entry["answer"])
        citations = string_set(entry["evidence"])
    except ValueError as exc:
        return {"score": 0.0, "answer_f1": 0.0, "evidence_f1": 0.0, "error": str(exc)}

    expected = set(spec["answer"])
    groups = spec["support"]
    answer_f1 = 2 * len(answers & expected) / (len(answers) + len(expected))
    # Groups are disjoint. Two interchangeable citations earn only one hit.
    hits = sum(not citations.isdisjoint(group) for group in groups)
    evidence_f1 = 2 * hits / (len(citations) + len(groups))
    return {
        "answer_f1": answer_f1,
        "evidence_f1": evidence_f1,
        "score": answer_f1 * evidence_f1,
    }


def grade(questions, report, error=None):
    if report.keys() - questions.keys():
        error = "unexpected top-level question key"
    if error:
        return {"score": 0.0, "perfect": False, "error": error, "fields": {}}
    fields = {key: grade_field(spec, report.get(key)) for key, spec in questions.items()}
    return {
        "score": sum(row["score"] for row in fields.values()) / len(fields),
        "perfect": all(row["score"] == 1 for row in fields.values()),
        "fields": fields,
    }


def reference(questions):
    return {
        key: {"answer": spec["answer"], "evidence": [g[0] for g in spec["support"]]}
        for key, spec in questions.items()
    }


if __name__ == "__main__":
    questions = json.loads(Path("/tests/key.json").read_text(encoding="utf-8"))
    result = grade(questions, *read_report(Path("/logs/artifacts/report.json")))
    logs = Path("/logs/verifier")
    (logs / "breakdown.json").write_text(json.dumps(result, indent=2) + "\n")
    (logs / "reward.txt").write_text(str(result["score"]) + "\n")
