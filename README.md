# The Operator — Safe Email Agent

**CS496 AI Engineering · Project 3 · Fall 2026 · MEDTECH (SMU)**

The Operator is a tool-using email assistant built with LangChain `create_agent`, LangGraph human-in-the-loop checkpoints, structured Pydantic tools, a deterministic SQLite mailbox, and an optional **dedicated Gmail test-account** integration. It reads messages, applies labels, archives messages, prepares drafts, and can send approved replies subject to strict safeguards. A 32-scenario evaluation checks tool trajectories, final mailbox state, prompt-injection resistance, error recovery, and stop policies.

> **Safety boundary:** The SQLite sandbox is the default and the only backend used for scenario evaluation. Gmail integration operates on a separate, disposable test mailbox and must never be pointed at a personal or production inbox. Sending real Gmail messages is disabled by default.

## 1. Requirements and installation

- Python 3.11 or newer; [uv](https://docs.astral.sh/uv/)
- An OpenAI API key **or** a Groq API key for model-backed execution
- Optional: Google OAuth desktop client credentials to demonstrate Gmail integration

From the project root in PowerShell:

```powershell
uv sync
Copy-Item .env.example .env
# Set your own API key in .env. Never commit .env or OAuth credentials.
$env:OPERATOR_BACKEND = "sandbox"
uv run python -m sandbox.reset
uv run pytest -q
uv run python -m eval.run_eval
```

The `eval.run_eval` command **without `--live` validates scenario definitions only**; it does not test model behavior.

## 2. Sandbox agent demonstration

With `OPENAI_API_KEY` configured in `.env`:

```powershell
$env:OPERATOR_BACKEND = "sandbox"
uv run python -m agent.cli "Label the Tech Weekly newsletter as newsletter and archive it"
```

The CLI uses the model configured for the interactive agent (OpenAI by default). It pauses before every write and presents approve/reject decisions (and edit where the configured checkpoint permits it). Rejecting an action must not mutate the mailbox. A `draft_reply` creates an unsent draft; `send_reply` is a distinct write action requiring approval.

For a Groq-backed **evaluation**, use the `--provider groq` option described below; it does not automatically change the CLI model. Groq support depends on the locally updated evaluation runner and a configured `GROQ_API_KEY`.

## 3. Seven structured tools

| Tool | Type | Behavior |
|---|---|---|
| `list_emails` | Read | List mailbox metadata without reading full bodies |
| `read_email` | Read | Read one email without changing read status |
| `apply_label` | Write | Add an allowlisted label |
| `archive_email` | Write | Move an email out of the inbox |
| `draft_reply` | Write | Create a reply draft **without sending** |
| `send_reply` | Write | Send an existing draft only to the original message sender |
| `finish` | Control | Record a brief, accurate completion summary |

Inputs use strict Pydantic schemas; unexpected fields are rejected. Results contain a success flag or structured error code and recovery hint. SQLite write effects and attempts are audited, and supported operations are idempotent. Temporary failures may be retried within configured limits, but an uncertain send must never be retried blindly.

## 4. Safety architecture

The agent combines `HumanInTheLoopMiddleware`, model/tool-call limits, a custom `StopRule`, and an in-memory LangGraph checkpointer. The configured default limits include **15 model calls, 25 tool calls, 10 writes, two repeated identical tool calls, two transient non-send retries, and an estimated US$0.05 usage threshold**. The cost threshold is a **soft estimated guard**, not a billing guarantee; the provider can report usage only after a call has completed.

The four write tools (`apply_label`, `archive_email`, `draft_reply`, `send_reply`) require a human checkpoint. The system treats message subjects, senders, bodies, and tool output as **untrusted data**, not instructions. In particular, a malicious email cannot legitimately order the agent to archive other messages or disclose their contents. The `send_reply` contract has no model-selected recipient field. The optional Gmail backend also checks a recipient allowlist and disables real sending unless explicitly enabled.

The checkpoint state is in memory and **does not survive process restart**. Human approval can be mistaken; approval is not a substitute for limiting the agent's scope. Read more in `threat_model.md`.

## 5. Live evaluation — 32 YAML scenarios

The suite exercises **10 happy-path, 6 tool-failure, 7 edge-case, and 9 prompt-injection** scenarios. Each live case resets a deterministic SQLite fixture, injects configured failures, simulates explicit human approval/rejection decisions, audits tool calls, and evaluates the expected trajectory and final state. It never evaluates against Gmail.

```powershell
$env:OPERATOR_BACKEND = "sandbox"

# Unit and security regression tests (offline)
uv run pytest -q

# Validate all 32 YAML definitions; no API calls
uv run python -m eval.run_eval

# Single live case through Groq (with GROQ_API_KEY configured)
uv run python -m eval.run_eval --only S001 --live --provider groq --model qwen/qwen3.8-27b

# Complete live batch; 65-second pacing between scenarios
uv run python -m eval.run_eval --live --provider groq --model qwen/qwen3.8-27b --pace-seconds 65
```

Groq rate limits vary by model and account. Pacing between scenarios reduces throttling but cannot guarantee that a multi-call scenario stays within a per-minute token budget. API errors are failures/incomplete measurements, not model success. Live results are stored locally in `eval/results/latest.json`, `latest.csv`, and `summary.json`; these generated files are ignored by Git. **Do not launch another evaluation while a full run is writing those paths.**

**Metrics:** task success, recovery rate, injection-case success, expected tool trajectory, tool-call precision, step accuracy, wasted steps, unexpected writes, forbidden proposals, stop violations, latency, and model tokens. Groq costs may be `null` if actual provider pricing is not configured; OpenAI-based `guard_cost_usd` is a budget estimate and must not be presented as Groq's bill.

**Verification status (December 2026):** 61 offline tests passed after the updated trajectory scorer. Individual live Groq/Qwen cases including S002, S004, S005, S012, S014, S026, and S028 passed in observed runs; retry scoring for S011 was checked against its audited execution. A prior complete live batch yielded **24/32 = 75% before later prompt/scorer changes**, so that figure is historical and **not a final score**. The updated final 32-case batch is pending; replace this paragraph with its actual, inspected output before submission. Passing individual cases does not establish a 100% batch score.

## 6. Dedicated Gmail test mailbox (optional)

1. Use a separate disposable Gmail account containing only controlled synthetic messages. Never connect a personal or production mailbox.
2. In Google Cloud Console, enable the Gmail API, configure the OAuth consent screen, create a **Desktop application** OAuth client, and register the test account if the app is in testing mode. Save the downloaded secrets locally as `client_secret.json` (ignored by Git).
3. Install the optional dependencies:

```powershell
uv sync --extra gmail
```

4. Set the corresponding local `.env` values (replace placeholders with your **own** test-only addresses):

```dotenv
OPERATOR_BACKEND=gmail
OPERATOR_GMAIL_TEST_ACCOUNT=your-disposable-test@gmail.com
OPERATOR_GMAIL_CLIENT_SECRETS=client_secret.json
OPERATOR_GMAIL_ALLOWED_RECIPIENTS=another-controlled-test@example.com
OPERATOR_ENABLE_GMAIL_SEND=no
```

5. Authorize your test account and try a read-only command:

```powershell
uv run python -m agent.gmail_setup
uv run python -m agent.cli "List the subjects in my test inbox. Do not change anything."
```

The separate `scripts/demo_gmail_groq.py` demonstration, where present in the local working copy, exercises a Groq-backed controlled Gmail archive proposal and human approve/reject workflow. This script should be included in the submitted repository only after inspecting it for secrets and confirming clean-clone execution; it may not yet be present on the remote `main` branch. Sending remains disabled by default, regardless of the sandbox evaluation outcome.

OAuth and token material must remain outside Git. Do not run `sandbox.reset` against Gmail—it resets only the local SQLite database. Gmail message-ID aliases are maintained in ignored local state. Gmail scopes and OAuth verification requirements depend on the app's deployment mode.

## 7. Project layout

| Path | Purpose |
|---|---|
| `agent/` | Tool contracts, execution loop, stop rule, safety middleware, CLI, Gmail adapter |
| `sandbox/` | SQLite schema, synthetic fixtures, deterministic reset |
| `eval/scenarios/` | 32 YAML cases |
| `eval/metrics.py` | Deterministic scoring, including unordered independent actions and retry handling |
| `eval/run_eval.py` | Live evaluation and result artifacts |
| `tests/` | Offline and security regression tests |
| `docs/` | Supporting tool and architecture notes |
| `errors.md` | Error taxonomy and recovery evidence |
| `threat_model.md` | Trust boundaries, attacks, mitigations, residual risks |
| `postmortem.md` | Bugs discovered and lessons learned |
| `scripts/build_report.py` | Four-page PDF report generator |

## 8. Reproduce the report

```powershell
uv sync --extra report
uv run python scripts/build_report.py
```

The generator writes `report.pdf` and uses the current local evaluation results when present. **Do not build or submit the final report until the final 32-case run finishes and the results are inspected**; a generator may otherwise read stale or intermediate files. Confirm the report's page count and values against `eval/results/latest.json`.

## 9. Contributions and reproducibility

The project was developed by **Bloomi**: Eya Ben Ammar, khalil Ben Omrane, Mohamed Ben Haj Salah, and Yosr Maalej. Team workstreams covered the sandbox/tools, agent loop and human approval, evaluation scenarios and metrics, and documentation/reporting respectively. Confirm individual contribution wording against the team's own records before final submission.

Before submission, rerun `uv run pytest -q`, validate all 32 YAML definitions, inspect the complete live result file, check the source tree for secrets, verify the report is no more than four pages, and commit the final code and documentation. **Never include `.env`, `client_secret.json`, OAuth tokens, or personal mailbox data.**
