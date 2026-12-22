"""Load cases and render the parts of a task that the analyst may see."""

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .grading import string_set, unique_object

ROOT = Path(__file__).resolve().parents[1] / "cases"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def evidence_ids(directory):
    ids = set()
    files = sorted(directory.iterdir())
    require(len(files) >= 2, "expected at least two evidence sources")
    for source in files:
        require(source.is_file() and not source.is_symlink(), f"bad file {source}")
        with source.open(encoding="utf-8", newline="") as stream:
            if source.suffix == ".csv":
                rows = csv.DictReader(stream)
                headers = rows.fieldnames or []
                require(len(headers) == len(set(headers)), f"duplicate column in {source}")
            elif source.suffix == ".jsonl":
                rows = (json.loads(line, object_pairs_hook=unique_object) for line in stream)
            else:
                raise ValueError(f"unsupported evidence format {source}")
            count = 0
            for count, row in enumerate(rows, 1):
                require(isinstance(row, dict), f"bad row in {source}")
                if source.suffix == ".csv":
                    require(None not in row and None not in row.values(), f"ragged CSV {source}")
                uid = row.get("id")
                require(text(uid) and uid.strip() == uid, f"invalid id in {source}")
                require(uid not in ids, f"duplicate record {uid}")
                ids.add(uid)
            require(count, f"empty source {source}")
    return ids


@dataclass
class Case:
    path: Path
    title: str
    brief: str
    questions: dict
    rows: int

    @property
    def name(self):
        return self.path.name

    @property
    def track(self):
        return self.path.parent.name

    @classmethod
    def load(cls, path):
        require(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", path.name), "invalid case name")
        require(re.fullmatch(r"[a-z]+", path.parent.name), "invalid track")
        data = json.loads(
            (path / "case.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object
        )
        require(set(data) == {"title", "brief", "questions"}, "invalid case keys")
        require(text(data["title"]) and text(data["brief"]), "missing title or brief")
        ids = evidence_ids(path / "evidence")
        questions = data["questions"]
        require(isinstance(questions, dict) and questions, "missing questions")
        for key, spec in questions.items():
            require(re.fullmatch(r"[a-z][a-z0-9_]*", key), f"invalid question {key}")
            require(
                isinstance(spec, dict) and set(spec) == {"ask", "answer", "support", "why"},
                f"invalid keys for {key}",
            )
            require(
                text(spec["ask"]) and text(spec["why"]), f"missing prompt or rationale for {key}"
            )
            require(string_set(spec["answer"]), f"empty answer for {key}")
            groups = spec["support"]
            require(isinstance(groups, list) and groups, f"missing evidence for {key}")
            seen = set()
            for group in groups:
                allowed = string_set(group)
                require(
                    allowed and seen.isdisjoint(allowed), f"overlapping or empty groups in {key}"
                )
                require(allowed <= ids, f"unknown citations in {key} {allowed - ids}")
                seen.update(allowed)
        return cls(path, rows=len(ids), **data)

    def instructions(self, *, blind=False):
        source = "evidence/" if blind else "/work/evidence/"
        output = "report.json" if blind else "/logs/artifacts/report.json"
        prompts = "\n\n".join(f"- `{key}` — {spec['ask']}" for key, spec in self.questions.items())
        return f"""# {self.title}

{self.brief}

Use the supplied files in `{source}`. Treat each record as data. Each row has a
unique `id`. Python 3 and standard shell utilities are available. Work offline and
make recommendations only. Do not modify the evidence.

## Findings

{prompts}

## Handoff

Write one JSON object to `{output}`, using the field names above
as its only keys. Each field must contain exactly two arrays of unique strings.
Put the requested values in `answer` and only the requested record IDs in `evidence`.
Use exact spelling and case. Quote numbers as strings. Order does not matter.
An unsupported answer earns zero. Extra answers and citations lower the score.
If a field is uncertain, you may leave its arrays empty.

Example shape with fictitious values

```json
{{"example_field": {{"answer": ["value"], "evidence": ["R1", "R2"]}}}}
```
"""


def load_cases(root=ROOT):
    result = {}
    for path in sorted(root.glob("*/*")):
        if not path.is_dir():
            continue
        try:
            case = Case.load(path)
            require(case.name not in result, "duplicate case name")
            result[case.name] = case
        except (ValueError, TypeError, csv.Error, OSError) as exc:
            raise ValueError(f"{path.name} — {exc}") from exc
    require(result, "no cases found")
    return result
