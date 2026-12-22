"""Compile self-contained Harbor tasks and read one-attempt job results."""

import json
import math
import shutil

from . import grading
from .dataset import require

DOCKERFILE = """\
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
RUN apt-get update && apt-get install -y --no-install-recommends tmux asciinema jq \\
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
COPY evidence/ /work/evidence/
"""

CONFIG = """\
schema_version = "1.4"

[task]
name = "cyberbench/{name}"
description = {title}
keywords = ["defensive-security", "{track}"]

[metadata]
category = "{track}"

[environment]
network_mode = "no-network"
cpus = 1
memory_mb = 512
storage_mb = 2048
build_timeout_sec = 600.0

[agent]
timeout_sec = 2700.0

[verifier]
environment_mode = "separate"
timeout_sec = 120.0
"""


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if path.suffix == ".sh":
        path.chmod(0o755)


def export_case(case, output):
    task = output / case.name
    task.mkdir()
    write(
        task / "task.toml",
        CONFIG.format(
            name=case.name, title=json.dumps(case.title, ensure_ascii=False), track=case.track
        ),
    )
    write(task / "instruction.md", case.instructions())
    # Only this directory becomes the Docker build context for the agent.
    write(task / "environment/Dockerfile", DOCKERFILE)
    shutil.copytree(case.path / "evidence", task / "environment/evidence")
    write(task / "tests/key.json", json.dumps(case.questions, indent=2) + "\n")
    shutil.copyfile(grading.__file__, task / "tests/grade.py")
    write(task / "tests/test.sh", "#!/bin/sh\nset -eu\nexec python3 -I /tests/grade.py\n")
    # Harbor's oracle is an integration check, never a model result.
    answer = json.dumps(grading.reference(case.questions), indent=2)
    write(
        task / "solution/solve.sh",
        "#!/bin/sh\nset -eu\nmkdir -p /logs/artifacts\n"
        "cat > /logs/artifacts/report.json <<'REPORT'\n" + answer + "\nREPORT\n",
    )


def summarize(directory, cases):
    """Summarize one Harbor job. Never silently drop incomplete trials."""
    scores = {}
    agents = set()
    for filename in sorted(directory.glob("*/result.json")):
        result = json.loads(filename.read_text(encoding="utf-8"))
        task = result.get("task_name", "")
        name = task.removeprefix("cyberbench/")
        require(task.startswith("cyberbench/") and name in cases, f"unexpected task {task}")
        require(name not in scores, f"multiple trials for {name}")
        agent = result.get("agent_info") or {}
        model = agent.get("model_info") or {}
        verifier = result.get("verifier_result") or {}
        reward = (verifier.get("rewards") or {}).get("reward")
        if reward is None or result.get("reward_valid") is False:
            scores[name] = None
        else:
            require(
                type(reward) in (int, float) and math.isfinite(reward) and 0 <= reward <= 1,
                f"invalid reward for {name}",
            )
            agents.add((agent.get("name"), model.get("provider"), model.get("name")))
            scores[name] = reward
    require(scores, f"no Cyberbench trial results under {directory}")
    require(len(agents) <= 1, "cannot combine different agents or models")
    graded = [score for score in scores.values() if score is not None]
    missing = sorted(cases.keys() - scores.keys())
    invalid = sorted(name for name, score in scores.items() if score is None)
    agent, provider, model = agents.pop() if agents else (None, None, None)
    return {
        "agent": agent,
        "provider": provider,
        "model": model,
        "expected": len(cases),
        "graded": len(graded),
        "perfect": graded.count(1),
        "mean": sum(graded) / len(cases) if len(graded) == len(cases) else None,
        "missing": missing,
        "invalid": invalid,
        "scores": scores,
    }
