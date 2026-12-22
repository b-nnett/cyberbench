import json
import tempfile
import unittest
from pathlib import Path

from cyberbench.grading import MAX_BYTES, grade, read_report, reference

KEY = {"scope": {"answer": ["red", "blue"], "support": [["a", "b"], ["c"]]}}


def score(answers, citations):
    return grade(KEY, {"scope": {"answer": answers, "evidence": citations}})["score"]


class Scoring(unittest.TestCase):
    def test_equivalent_evidence_and_unordered_sets(self):
        self.assertEqual(score(["blue", "red"], ["c", "b"]), 1)
        self.assertTrue(grade(KEY, reference(KEY))["perfect"])

    def test_partial_both_dimensions(self):
        self.assertAlmostEqual(score(["red"], ["b"]), (2 / 3) ** 2)
        self.assertAlmostEqual(score(["red", "blue", "orange"], ["a", "c"]), 4 / 5)
        self.assertAlmostEqual(score(["red", "blue"], ["a", "b", "c"]), 4 / 5)

    def test_evidence_required(self):
        for evidence in ([], ["missing"], ["A", "C"]):
            self.assertEqual(score(["red", "blue"], evidence), 0)
        self.assertEqual(score(["wrong"], ["a", "c"]), 0)

    def test_invalid_fields(self):
        for answers in (True, None, {}, "red", ["red", "red"], [True], [["red"]], [" red"]):
            self.assertEqual(score(answers, ["a"]), 0)
        self.assertEqual(score(["red"], ["a", "a"]), 0)
        self.assertEqual(grade(KEY, {})["score"], 0)
        self.assertEqual(grade(KEY, {"extra": {}, **reference(KEY)})["score"], 0)

    def test_missing_or_bad_field_does_not_erase_good_field(self):
        key = dict(KEY, second=KEY["scope"])
        for report in (reference(KEY), dict(reference(KEY), second={"evidence": ["a"]})):
            self.assertEqual(grade(key, report)["score"], 0.5)

    def test_submission_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            self.assertIsNotNone(read_report(path)[1])
            for raw in (
                b"",
                b"[]",
                b"null",
                b"\xff",
                b'{"k":{"a":1,"a":2}}',
                b"[" * 2000,
                b" " * MAX_BYTES + b"{}",
            ):
                path.write_bytes(raw)
                self.assertIsNotNone(read_report(path)[1])
                self.assertEqual(grade(KEY, *read_report(path))["score"], 0)
            path.write_text(json.dumps(reference(KEY)))
            self.assertTrue(grade(KEY, *read_report(path))["perfect"])
            link = Path(tmp) / "link"
            link.symlink_to(path)
            self.assertIsNotNone(read_report(link)[1])
