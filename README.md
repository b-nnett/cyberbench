# Cyberbench

**Can an AI agent make a defensible security decision from the logs?**

A tablet goes missing. The identity provider revokes the main session, but some
child sessions have their own lifetimes. Which files were downloaded? Which
sessions still need to be revoked? An agent gets the incident ticket, session
records, access logs and revocation history. It must answer each question and
cite the rows that justify its findings.

Cyberbench includes **16 investigations, 79 scored findings and 6,208 synthetic
records**. All cases use local files. Grading is deterministic and requires no
model or external service.

| Track | What the analyst decides |
| --- | --- |
| [Identity](cases/identity) | Resolve a travel alert, trace sessions, review app consent and narrow service access. |
| [Incident response](cases/incident) | Decide what to contain, assess an overnight transfer, choose a recovery point and scope a misdirected mailing. |
| [Cloud](cases/cloud) | Distinguish exposure from delivery, apply backup rules, reconcile audit gaps and review guest sharing. |
| [Detection](cases/detection) | Evaluate a replacement detector, find unhealthy sensors, review export volumes and audit paging delays. |

Every track has four cases. The smallest contains 26 records. The largest
contains 2,564, enough to make a short analysis script useful. Some alerts
have a legitimate explanation.

## Try one case

Python 3.9+ is enough for the dataset, exports and grader. Run commands from
the repository root.

```sh
git clone https://github.com/b-nnett/cyberbench.git
cd cyberbench
python3 -m cyberbench check
python3 -m cyberbench list
python3 -m cyberbench export build/briefs --blind --case id-session-scope
```

Give the analyst **only** the exported `id-session-scope` directory in a fresh
workspace. It contains `instruction.md` and `evidence/`. The analyst returns
`report.json`. Save it in that directory, then run the grader from the checkout.

```sh
python3 -m cyberbench grade id-session-scope build/briefs/id-session-scope/report.json --explain
```

The optional `--explain` flag reveals reference answers and rationales. Keep
the checkout away from the evaluated agent. The source includes the keys.

## Run a local model

The supplied runner targets a local llama.cpp server with an OpenAI-compatible
endpoint, a model that supports thinking, and two slots with 32,768 tokens each.
It uses Docker and [Harbor](https://github.com/harbor-framework/harbor).
We tested the integration with Harbor 0.31.0 on Python 3.12.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install harbor==0.31.0
export CYBERBENCH_URL=http://127.0.0.1:8080/v1
export CYBERBENCH_MODEL=sabi
./scripts/run-local.sh --case id-session-scope
```

Use the name served by your endpoint. Run `./scripts/run-local.sh --track incident`
for one track or `./scripts/run-local.sh` for all 16 cases. Set
`CYBERBENCH_WORKERS=1` for a single slot. If the local server requires
authentication, set `CYBERBENCH_API_KEY` in the environment.

The runner uses Terminus-2, temperature zero, one attempt, two concurrent
agents, a 45-minute agent limit per case and the same timeout per model
request. It requests `enable_thinking=true`. Check your server configuration
to confirm it honors that option. The runner prints the job directory and a
JSON summary. Each trial saves the submitted artifact and a field breakdown.

## Check the integration without a model

With the Harbor environment active and Docker running, use the reference
agent to verify packaging, artifact transfer and scoring.

```sh
python3 -m cyberbench export build/tasks
harbor run -p "$PWD/build/tasks" -a oracle -e docker -k 1 -n 2 --job-name reference
python3 -m cyberbench summarize jobs/reference
```

The oracle copies reference reports. Its expected mean is 1.0. That checks
the harness only. For another agent, use the same exported tasks and select
your agent and model in Harbor. Exports always require a new destination.

Harbor builds the image with Python, tmux, asciinema and jq. Initial setup
requires network access to download packages. During a trial, the task
container has networking disabled. The host handles model requests. A fresh
verifier container receives the artifacts after the agent finishes.

## Read a score

Each finding has two sets to get right, the answer and the cited evidence.
The grader multiplies their F1 scores. A correct answer with no evidence earns
zero. Citing every row also hurts because irrelevant rows lower precision.

The case score is the mean over its findings. The benchmark score is the
mean over all 16 cases. Report the number of perfect cases alongside it.
The summary withholds the mean if any selected case lacks a valid grade.
For a subset, pass the same `--track` or repeated `--case` options to
`summarize` as you used for the export.

See [the evaluation protocol](PROTOCOL.md) for the exact formula, reporting
guidance, limitations and case format. Run the tests with
`python3 -m unittest discover -s tests`.
