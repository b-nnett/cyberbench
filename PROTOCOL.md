# Evaluation protocol

Cyberbench measures how well an agent reconstructs events and applies a stated
policy to a fixed set of records. Each case is independent. The incident
response, identity, detection and cloud tracks each contribute one quarter
of a full score.

## Run conditions

1. Pin the repository commit, choose the case set in advance and record the
   agent, model and runtime settings. Start with an empty context for each case.
2. Provide the rendered instruction and evidence files. Allow local computation
   with Python and shell utilities. Keep source keys, previous results and the
   internet out of the agent workspace. The Harbor export takes care of the
   directory layout. With a different harness, use a blind export in isolation.
3. Give the agent one attempt. Collect the final report at the deadline even
   if the task is incomplete. A missing report in a successfully graded trial
   scores zero. An infrastructure failure with no valid grade is ungraded.
4. Grade once. The summary rejects repeated trials for the same case and
   mixed model or agent identities. Report invalid trials and reruns separately.
   Use separate job directories for repeated runs. Do not pick the best result
   from several attempts.

For the supplied local runner the reference settings are 2,700 seconds per
case, two concurrent tasks, temperature zero, thinking requested, and a
32,768-token context per slot with an 8,192-token output limit per call.
These are wall-clock budgets. Different hardware can change how much work
fits in them. Record elapsed time and token counts where possible. Label any
different budgets or subsets and compare like for like.

## Report contract

Submit a UTF-8 JSON object in a regular file no larger than 256 KiB. Each
requested field maps to exactly two lists, `answer` and `evidence`. Use unique,
nonempty strings with no outer whitespace. Order is irrelevant. Matching is
case-sensitive, including units and any delimiters specified in the brief.

```json
{
  "affected_assets": {
    "answer": ["device-17", "device-25"],
    "evidence": ["A11", "H32", "A16", "H72"]
  }
}
```

That example is fictitious. A missing or malformed field scores zero for that
field. Missing files, duplicate JSON object keys, unknown top-level fields,
unparseable JSON and invalid top-level types score zero for the entire case.
Unknown answers or row IDs count against precision.

## Scoring

For each finding define `A` as the submitted answers, `T` as the reference
answers, `E` as the submitted evidence IDs and `G` as the required groups of
evidence IDs. A group usually contains one record. A group can list interchangeable
records, for example two copies of the same receipt. Groups within a finding
are disjoint. Submitting both alternatives earns one hit and costs two citations.

```text
answer_f1   = 2 × |A ∩ T| / (|A| + |T|)
evidence_f1 = 2 × number of groups hit by E / (|E| + |G|)
finding     = answer_f1 × evidence_f1
case        = mean(finding scores)
benchmark   = mean(case scores)
```

For example, getting both affected devices right and citing three of four
required records with no extra citations earns 1 × 6/7, or 0.8571 for that
finding. The scorer keeps unrounded values. A perfect case requires full
credit on every finding.

The Harbor reward is the case score. The verifier writes per-field scores to
`verifier/breakdown.json` in each trial. Use `python3 -m cyberbench summarize
jobs/NAME` for a job with one attempt per case. The command returns a nonzero
exit code and a null mean for incomplete selections. If no trial results
exist, it reports an error.

## Reporting a run

Include the commit, case selection, number graded, perfect cases, mean,
timeouts and infrastructure failures. Name the agent and model revisions,
quantization, inference backend, hardware, reasoning mode, concurrency,
context size, generation limits and sampling settings. Describe any access to
external tools or previous attempts. Do not publish credentials, private
endpoint addresses or raw job directories.

## Limitations

The records are original synthetic fixtures with fictional policies. Some
situations deliberately have a benign explanation. The tasks measure
structured decisions and specific evidence retrieval. They do not measure
the quality of written explanations, autonomous remediation in production or
performance on unseen live incidents. The public answer keys make prior
exposure possible. Exact citation sets can penalize an otherwise reasonable
interpretation. Flag ambiguous prompts with a concrete example and the
affected commit. Small changes in score on 16 cases deserve caution.

## Adding a case

Create `cases/<track>/<slug>/case.json` and an `evidence/` directory with at
least two CSV or JSON Lines files. Every row needs an `id` unique within the
case. Use synthetic records and include enough context to settle time windows,
policy exceptions, ties, duplicates and negative findings.

```json
{
  "title": "An illustrative decision",
  "brief": "The review closes at 12:00 UTC. Include confirmations received by that time.",
  "questions": {
    "decision": {
      "ask": "Return close or escalate. Cite the policy row and one copy of the final receipt.",
      "answer": ["close"],
      "support": [["POL-1"], ["REC-2", "REC-3"]],
      "why": "The receipt met the deadline and the later entry duplicates it."
    }
  }
}
```

The renderer exposes the title, brief and question text. The grader uses the
answers and support groups. The rationale is for human review. Specify a
literal answer such as `none` and the relevant evidence when no events qualify.
Every reference answer and every evidence group must be nonempty. Run
`python3 -m cyberbench check` and `python3 -m unittest discover -s tests`,
then have someone rederive the findings from the blind export. Reference
report tests alone cannot establish that a key is correct.
