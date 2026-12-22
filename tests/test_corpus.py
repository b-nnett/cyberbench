import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cyberbench.dataset import Case, load_cases
from cyberbench.grading import grade, reference
from cyberbench.harbor import export_case, summarize


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases()

    def test_keys_and_controls(self):
        for case in self.cases.values():
            with self.subTest(case=case.name):
                questions = case.questions
                report = reference(questions)
                self.assertTrue(grade(questions, report)["perfect"])
                self.assertEqual(grade(questions, {})["score"], 0)
                for field in report.values():
                    field["evidence"] = []
                self.assertEqual(grade(questions, report)["score"], 0)
                for key, spec in questions.items():
                    for group in spec["support"]:
                        for alternate in group[1:]:
                            replacement = reference(questions)
                            ids = replacement[key]["evidence"]
                            ids[ids.index(group[0])] = alternate
                            self.assertTrue(grade(questions, replacement)["perfect"])

    def test_invalid_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = self.cases["id-session-scope"].path
            target = Path(tmp) / "identity" / src.name
            shutil.copytree(src, target)
            path = target / "case.json"
            data = json.loads(path.read_text())
            for issue in ([["a-fake-id"]], [["S24"], ["S24"]], []):
                data["questions"]["root"]["support"] = issue
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    Case.load(target)

    def test_blind_export_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "blind"
            cmd = [
                sys.executable,
                "-m",
                "cyberbench",
                "export",
                str(folder),
                "--blind",
                "--case",
                "id-session-scope",
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            case = folder / "id-session-scope"
            self.assertEqual({x.name for x in case.iterdir()}, {"instruction.md", "evidence"})
            prompt = (case / "instruction.md").read_text()
            self.assertIn("`report.json`", prompt)
            self.assertNotIn("/work/", prompt)
            self.assertNotIn("/logs/", prompt)
            self.assertNotEqual(subprocess.run(cmd, check=False, capture_output=True).returncode, 0)

    def test_harbor_build_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            for case in self.cases.values():
                export_case(case, Path(tmp))
                task = Path(tmp) / case.name
                self.assertEqual(
                    {x.name for x in (task / "environment").iterdir()}, {"Dockerfile", "evidence"}
                )
                prompt = (task / "instruction.md").read_text()
                for field in case.questions.values():
                    self.assertIn(field["ask"], prompt)
                    self.assertNotIn(field["why"], prompt)
                self.assertIn("/logs/artifacts/report.json", prompt)
                config = (task / "task.toml").read_text()
                self.assertIn('network_mode = "no-network"', config)
                self.assertIn('environment_mode = "separate"', config)
                self.assertTrue((task / "tests/grade.py").is_file())

    def test_one_attempt_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cases = {"first": None, "second": None}

            def trial(subdir, name, value, valid=True, agent="oracle"):
                path = folder / subdir / "result.json"
                path.parent.mkdir(exist_ok=True)
                path.write_text(
                    json.dumps(
                        {
                            "task_name": f"cyberbench/{name}",
                            "agent_info": {"name": agent},
                            "reward_valid": valid,
                            "verifier_result": {"rewards": {"reward": value}},
                        }
                    )
                )

            trial("trial1", "first", 1)
            self.assertEqual(summarize(folder, cases)["missing"], ["second"])
            trial("trial2", "second", 0, valid=False, agent=None)
            self.assertIsNone(summarize(folder, cases)["mean"])
            self.assertEqual(summarize(folder, cases)["invalid"], ["second"])
            trial("trial2", "second", 0.25)
            self.assertEqual(summarize(folder, cases)["mean"], 0.625)
            trial("trial2", "second", 0.25, agent="other")
            with self.assertRaisesRegex(ValueError, "different agents"):
                summarize(folder, cases)
            trial("trial2", "second", 0.25)
            trial("trial3", "second", 0.9)
            with self.assertRaisesRegex(ValueError, "multiple trials"):
                summarize(folder, cases)
