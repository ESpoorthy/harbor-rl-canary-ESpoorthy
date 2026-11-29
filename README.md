# Harbor RL Evaluation Canary

**Engineering internship take-home · Harbor task design, agent evaluation, reward shaping, and verifier hardening**

A Harbor coding task built around a deliberately faulty Python payment-reconciliation CLI. The agent is asked to repair three defects of increasing difficulty. The verifier awards independent partial credit and uses randomized inputs to make a fixed-output shortcut less useful.

> **Evaluation status (29 November 2026): implementation prepared; experiment evidence incomplete.** This repository is an honest snapshot of the task and verifier code. It is **not yet a complete take-home submission**: the required three-trial Baseline and three-trial Ablation groups, committed result/trajectory artifacts, final anti-cheat proof, transcript export, and walkthrough video are still outstanding. No missing scores or evidence are fabricated.

| Resource | Link / status |
|---|---|
| Assignment specification | [Harbor RL internship take-home](https://gist.github.com/sandys/ac4728e70b4de9e04c8038221b614fce) |
| Repository | [ESpoorthy/harbor-rl-canary-ESpoorthy](https://github.com/ESpoorthy/harbor-rl-canary-ESpoorthy) |
| Five-minute walkthrough | **Not recorded yet** |

---

## 1. Task overview

The task is in \`tasks/reconcile-bug/\`. The agent repairs \`/app/reconcile.py\`, a command-line program that reads a CSV of payment transactions and prints a JSON summary.

**Input columns:** \`tx_id,timestamp,amount,status\`

**Required output fields:** \`total_valid_amount\`, \`valid_count\`, and \`failed_count\`.

The agent-facing instructions specify these rules:

- \`SUCCESS\` rows contribute to the valid count and total.
- \`FAILED\` rows contribute to the failed count.
- \`PENDING\` rows contribute to neither count.
- For repeated transaction IDs, the row with the latest timestamp wins.
- Timestamps may contain timezone offsets and must be compared as instants.
- Monetary amounts must be handled accurately to two decimal places.
- Malformed rows must be handled deterministically without crashing.

### Planted defects

| Bug | Difficulty | Starter defect | Expected behavior |
|---|---|---|---|
| 1 | Easy — CLI | The starter requires an undocumented \`--input\` flag. | Accept the documented positional CSV path. |
| 2 | Medium — logic | \`PENDING\` transactions are incorrectly counted as valid. | Count only \`SUCCESS\` as valid and \`FAILED\` as failed. |
| 3 | Hard — edge case | Duplicate resolution compares timestamp strings rather than normalized instants. | Compare timezone-aware timestamps as instants and retain the latest row per ID. |

The broken starter is \`environment/reconcile.py\`; the reference implementation is supplied by \`solution/solve.sh\`.

## 2. Implementation and verifier

### Reference solution

\`solution/solve.sh\` replaces the application with a Python implementation that:
- accepts a positional CSV path;
- parses timestamps and normalizes them to UTC;
- uses \`Decimal\` for monetary arithmetic;
- selects the latest valid row for each transaction ID; and
- counts \`SUCCESS\` and \`FAILED\` rows separately while excluding \`PENDING\`.

### Dense verifier

The published \`tests/test.sh\` runs three independent randomized checks:

| Check | Weight | Coverage |
|---|---:|---|
| CLI / surface behavior | 0.20 | Positional input, valid JSON output, expected fields, randomized amounts. |
| Transaction logic | 0.30 | \`SUCCESS\`, \`FAILED\`, \`PENDING\`, and a malformed amount. |
| Duplicate / timezone edge case | 0.50 | Duplicate transaction IDs where lexical timestamp order differs from UTC instant order. |
| **Total** | **1.00** | |

The checks add their own weights when they pass. This is intended to preserve partial credit when one aspect is correct and another fails.

### Reward-hacking attempt

\`solution/hack.sh\` replaces the application with a constant JSON response and ignores the input CSV. The randomized verifier is intended to reject this fixed-output shortcut.

**Important:** the final published dense verifier has not yet been re-run against \`nop\`, \`oracle\`, a partial oracle, and \`hack.sh\` as a complete calibration sequence. The anti-cheat design is present in code, but the required proof results are not yet recorded. Do not treat \`hack.sh = 0.00\` as an experimentally verified result.

## 3. Environment and sanity checks

- Harbor version used locally: \`0.26.0\`.
- Container base image: \`python:3.12-slim\`.
- Docker Desktop was confirmed running during local setup.

The following initial calibration outcomes were observed in local Harbor runs on 17 November 2026, before the final randomized dense verifier was published:

| Check | Observed reward | Evidence path |
|---|---:|---|
| Reconciliation task with \`nop\` | **0.000** | \`jobs/2026-11-17__21-36-36/result.json\` |
| Reconciliation task with \`oracle\` / \`solve.sh\` | **1.000** | \`jobs/2026-11-17__21-37-27/result.json\` |

These are historical sanity checks for the earlier verifier state. They do **not** replace the required final dense-verifier calibration.

## 4. LLM trial record

The assignment requires three valid Baseline trials and three valid Ablation trials using the same agent and model within the comparison. A provider exception is not an agent failure and must not be counted as a reward observation.

### Completed exploratory Groq observations

| Job | Completed trials | Reward observed | Verifier / qualification |
|---|---:|---:|---|
| \`2026-11-22__20-18-03\` | 1 | 1.000 | Groq \`openai/gpt-oss-120b\`; one completed observation and two rate-limit exceptions in the same job. |
| \`baseline-02-retry\` | 1 | 0.000 | Groq \`openai/gpt-oss-120b\`; binary verifier was active for this run. |
| \`baseline-03-retry\` | 1 | 0.000 | Groq \`openai/gpt-oss-120b\`; weighted verifier was active, so this is not a binary-scored observation. |

These are useful exploratory observations, but they are **not a valid completed Baseline group**: the verifier state and some agent arguments differed. They must not be combined into a single three-trial mean or used to claim a completed advantage comparison.

### Failed / incomplete provider attempts

| Job(s) | Completed trials | Outcome |
|---|---:|---|
| \`baseline-02\`, \`baseline-03\` | 0 each | Groq token-per-minute rate-limit exceptions. |
| \`ablation-01\`, \`ablation-02\`, \`ablation-03\` | 0 each | Groq rate-limit exceptions; no valid ablation rewards. |
| \`ablation-01-lowtoken\` | 0 | Groq rate-limit exceptions persisted with a lower completion-token cap. |
| \`baseline-openrouter-01\` | 0 | OpenRouter free-model daily request limit was exhausted. |

An OpenRouter preflight request to \`recursive/flint-v1.0:free\` did return \`API_READY\` at zero reported cost. The subsequent Harbor attempt failed on OpenRouter's free-model daily quota before a trial completed. No OpenRouter reward is counted.

**Experiment conclusion:** there is currently no valid 3-trial Ablation group, and no defensible Baseline-versus-Ablation comparison. The required group means and advantages are therefore intentionally left unreported.

## 5. Trajectory forensics and ablation

A failed Groq Baseline trajectory was inspected locally:

- **Job:** \`baseline-02-retry\`
- **Trial directory:** \`reconcile-bug__x4XBLMc\`
- **Observed behavior:** the agent generated a CSV with a leading space before the \`tx_id\` header, initially encountered the CLI mismatch, then used the undocumented \`--input\` flag and received an all-zero summary. It stopped without investigating why the result contained zero rows.

This indicates a failure to inspect and validate the output after the command returned successfully. It also supplies a concrete reason to encourage a quick smoke test and output inspection.

**Ablation hypothesis prepared locally (not yet evaluated):** add a small \`sample.csv\` fixture to the container and tell the agent to use it to smoke-test the CLI and inspect the JSON output, while reminding it that the fixture is not exhaustive and that timezone duplicates and malformed rows still require validation.

The fixture change was prepared in the local working copy but is **not present on the published \`main\` branch** and has no successful ablation trial evidence. It is not claimed as a demonstrated improvement.

## 6. RL reward interpretation

For a group of three comparable trials:

\`Mean reward = (R1 + R2 + R3) / 3\`

\`Advantage_i = R_i - Mean reward\`

A positive advantage means the trial scored above its group mean; a negative advantage means it scored below the mean. If all three rewards are identical, each advantage is zero, so the group provides no relative reward signal.

Dense rewards can distinguish useful intermediate work that a binary pass/fail score collapses to zero. Here, the intended weights are 0.20 for CLI behavior, 0.30 for business logic, and 0.50 for the timezone-aware duplicate edge case.

**Potential local optimum:** an agent could repeatedly earn the easier 0.50 from the CLI and logic checks while avoiding the harder edge case. If this pattern appeared, the next step would be to examine per-check outcomes and consider staged difficulty or rebalanced weights—not to assume that the current weights automatically solve exploration.

**Remaining reward-hacking risk:** a stronger agent could exploit an untested verifier assumption, infer patterns in generated inputs, or produce behavior tailored to the visible test distribution. More varied randomized cases, multiple seeds, metamorphic checks, and independent reference calculations would further reduce that risk.

No binary or dense group means, advantages, or ablation effect are reported because six comparable completed trials are not available.

## 7. AI tool workflow

- **Coding workflow:** OpenAI Codex was used during development.
- **Prompt-leakage control:** the agent-facing \`instruction.md\` describes the required input, output, and business rules without identifying bug locations or exposing the reference implementation.
- **Transcript:** the required exported and sanitized AI coding-tool transcript has not yet been added to \`ai_transcripts/\`.

## 8. Repository audit

The public default branch currently contains the task source and documentation:

\`\`\`text
.
├── .gitignore
├── README.md
├── ai_transcripts/
│   └── README.md                 # transcript export not yet added
├── jobs_summary/
│   └── README.md                 # result/trajectory evidence not yet added
└── tasks/
    └── reconcile-bug/
        ├── task.toml
        ├── instruction.md
        ├── environment/
        │   ├── Dockerfile
        │   └── reconcile.py
        ├── solution/
        │   ├── solve.sh
        │   └── hack.sh
        └── tests/
            └── test.sh
\`\`\`

### Current GitHub hygiene findings

- The repository is public and the connected account has push/admin permission.
- No \`.env\`, virtual environment, raw \`jobs/\` directory, API-key file, or other obvious credential file appears in the current default-branch tree.
- \`.gitignore\` excludes \`.env\`, \`.venv/\`, \`venv/\`, Python cache files, \`jobs/\`, and Docker data. Local Harbor helper folders \`.uv-bin/\`, \`.uv-tools/\`, and \`.uv-cache/\` are also excluded.
- The repository does **not** yet contain actual \`result.json\` or \`trajectory.json\` evidence files in \`jobs_summary/\`.
- The repository does **not** yet contain an exported AI transcript in \`ai_transcripts/\`.
- The repository does **not** yet contain a Loom or unlisted YouTube video URL.
- The ablation fixture described above is not yet committed to \`main\`.

This audit covers the current published tree. It is not a guarantee that no secret was ever present in an earlier commit; review repository history and rotate any key that may have been committed.

## 9. Reproduction

Run from the repository root with Docker Desktop running and Harbor installed:

\`\`\`bash
harbor run --path ./tasks/reconcile-bug --agent nop
harbor run --path ./tasks/reconcile-bug --agent oracle
\`\`\`

The LLM experiment commands depend on a working provider key and available quota. Do not commit keys or place them in command history. Run each distinct trial sequentially, with concurrency 1, and retain the actual Harbor \`result.json\` and \`trajectory.json\` files. Do not count rate-limit or authentication exceptions as agent failures.

## 10. Submission readiness

- [x] Three-bug task scaffold and agent-facing instructions are present.
- [x] Reference solution and deliberate fixed-output hack script are present.
- [x] Weighted randomized verifier is present.
- [x] Historical binary \`nop = 0.000\` and \`oracle = 1.000\` sanity outcomes were observed.
- [x] A concrete Baseline failure trajectory was inspected locally.
- [ ] Three valid, consistently configured Baseline trials and artifacts committed.
- [ ] One evidence-based Ablation change committed and three valid Ablation trials completed.
- [ ] All six implementations graded under both binary and dense rewards.
- [ ] Binary and dense means and group-relative advantages calculated.
- [ ] Final dense-verifier \`nop\`, \`oracle\`, partial-oracle, and \`hack.sh\` checks run and captured.
- [ ] Actual Baseline and Ablation \`result.json\` / \`trajectory.json\` files committed under \`jobs_summary/\`.
- [ ] Codex transcript exported, sanitized, and committed under \`ai_transcripts/\`.
- [ ] Five-minute unedited walkthrough recorded and linked.

**Submission note:** this repository can be shared as a transparent implementation snapshot, but it should not be represented as a completed take-home until the unchecked experiment, evidence, anti-cheat, transcript, and video items above are fulfilled.
