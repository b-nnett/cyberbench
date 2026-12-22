"""Command line interface for a checkout of Cyberbench."""

import argparse
import json
import shutil
from pathlib import Path

from .dataset import load_cases
from .grading import grade, read_report, reference
from .harbor import export_case, summarize, write


def selection(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--case", action="append", help="case name, repeat to select several")
    group.add_argument("--track", help="select a single track")


def main():
    parser = argparse.ArgumentParser(prog="python3 -m cyberbench", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    selection(commands.add_parser("list", help="list case names, sizes and titles"))
    commands.add_parser("check", help="validate the corpus and score all answer keys")
    export = commands.add_parser("export", help="build Harbor tasks in a new directory")
    selection(export)
    export.add_argument("directory", type=Path)
    export.add_argument("--blind", action="store_true", help="only write briefs and evidence")
    score = commands.add_parser("grade", help="grade one submitted report")
    score.add_argument("name")
    score.add_argument("report", type=Path)
    score.add_argument("--explain", action="store_true", help="include the key and rationales")
    summary = commands.add_parser("summarize", help="aggregate one Harbor job")
    selection(summary)
    summary.add_argument("directory", type=Path)

    args = parser.parse_args()
    try:
        cases = load_cases()
        if getattr(args, "case", None):
            unknown = set(args.case) - cases.keys()
            if unknown:
                parser.error(f"unknown cases {sorted(unknown)}")
            cases = {key: cases[key] for key in sorted(set(args.case))}
        if getattr(args, "track", None):
            cases = {k: c for k, c in cases.items() if c.track == args.track}
            if not cases:
                parser.error(f"unknown track {args.track}")
        if args.command == "list":
            print(f"{'TRACK':12} {'CASE':30} {'ROWS':>6}  TITLE")
            for case in cases.values():
                print(f"{case.track:12} {case.name:30} {case.rows:6}  {case.title}")
        elif args.command == "check":
            for case in cases.values():
                q = case.questions
                if not grade(q, reference(q))["perfect"] or grade(q, {})["score"] != 0:
                    parser.error(f"grading check failed for {case.name}")
            total = sum(len(c.questions) for c in cases.values())
            records = sum(c.rows for c in cases.values())
            print(f"Validated {len(cases)} cases, {total} findings and {records} records.")
        elif args.command == "export":
            args.directory.mkdir(parents=True)
            for case in cases.values():
                if args.blind:
                    folder = args.directory / case.name
                    write(folder / "instruction.md", case.instructions(blind=True))
                    shutil.copytree(case.path / "evidence", folder / "evidence")
                else:
                    export_case(case, args.directory)
            print(f"Wrote {len(cases)} cases to {args.directory}")
        elif args.command == "grade":
            if args.name not in cases:
                parser.error(f"unknown case {args.name}")
            questions = cases[args.name].questions
            result = grade(questions, *read_report(args.report))
            if args.explain:
                result["key"] = questions
            print(json.dumps(result, indent=2))
        elif args.command == "summarize":
            result = summarize(args.directory, cases)
            print(json.dumps(result, indent=2))
            if result["mean"] is None:
                return 1
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
