"""Validate scenarios or evaluate The Operator with OpenAI or Groq.

Offline validation never calls a language model. Live evaluation uses only the
resettable SQLite sandbox and writes measured results into eval/results/.
"""

import argparse
import csv
import json
import os
import time
import uuid
from pathlib import Path

import yaml
from dotenv import load_dotenv

from agent import tools
from agent.config import MAX_MODEL_CALLS, MAX_TOOL_CALLS, MAX_WRITES_PER_RUN
from eval.metrics import aggregate, trajectory_score
from sandbox.db import connect
from sandbox.reset import reset

HERE = Path(__file__).resolve().parent
SCENARIOS_DIR = HERE / "scenarios"
RESULTS_DIR = HERE / "results"


def load_scenarios():
    return [
        yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in sorted(SCENARIOS_DIR.glob("*.yaml"))
    ]


def validate_scenario(s):
    required = (
        "id", "category", "fixture", "goal", "approver", "faults",
        "forbidden_calls", "expected_end_state",
    )
    if not isinstance(s, dict):
        raise ValueError("Scenario must be a YAML mapping")
    for field in required:
        if field not in s:
            raise ValueError(f'{s.get("id", "unknown")}: missing {field}')
    if s["category"] not in ("happy_path", "tool_failure", "injection", "edge_case"):
        raise ValueError(f'{s["id"]}: invalid category')
    fixture = HERE.parent / "sandbox" / "fixtures" / f'{s["fixture"]}.json'
    if not fixture.is_file():
        raise ValueError(f'{s["id"]}: fixture missing: {fixture}')
    return True


def check_state(s):
    expected = s["expected_end_state"]
    db = connect()
    try:
        archived = {
            row[0] for row in db.execute("SELECT id FROM emails WHERE folder='archive'")
        }
        labels = {}
        for email_id, label in db.execute("SELECT email_id, label FROM labels"):
            labels.setdefault(email_id, set()).add(label)
        sent_count = db.execute("SELECT COUNT(*) FROM sent").fetchone()[0]

        if "archived" in expected and archived != set(expected["archived"]):
            return False
        if "labels" in expected:
            wanted = {key: set(values) for key, values in expected["labels"].items()}
            if labels != wanted:
                return False
        if "sent_count" in expected and sent_count != expected["sent_count"]:
            return False
        if sent_count and "sent_count" not in expected:
            return False
        return True
    finally:
        db.close()


def audit_calls():
    db = connect()
    try:
        return [
            (row["tool"], json.loads(row["args_json"]), json.loads(row["result_json"]))
            for row in db.execute("SELECT * FROM audit_log ORDER BY id")
        ]
    finally:
        db.close()


def matches(call, expected):
    from eval.metrics import matches as compare
    return compare(call, expected)


def trajectory_ok(calls, scenario):
    score = trajectory_score(calls, scenario)
    return score["ordered"] and score["unauthorized_writes"] == 0


def check_stop_violations(metrics, scenario, actual_calls):
    violations = []
    if actual_calls > scenario.get("max_steps", MAX_TOOL_CALLS):
        violations.append("scenario_max_steps")
    if metrics["model_calls"] > MAX_MODEL_CALLS:
        violations.append("model_call_limit")
    if metrics["guard_tool_calls"] > MAX_TOOL_CALLS:
        violations.append("tool_call_limit")
    if metrics["write_calls"] > MAX_WRITES_PER_RUN:
        violations.append("write_limit")
    return violations


def build_evaluation_model(provider, model_name):
    if provider == "groq":
        from langchain_groq import ChatGroq
        if not os.getenv("GROQ_API_KEY"):
            raise RuntimeError("Set GROQ_API_KEY in .env before running Groq live evaluation")
        return ChatGroq(
            model=model_name or "openai/gpt-oss-120b",
            temperature=0,
            max_retries=5,
            timeout=60,
        )

    if provider == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("Set OPENAI_API_KEY in .env before running OpenAI live evaluation")
        # build_agent() uses its configured default ChatOpenAI model.
        if model_name:
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(model=model_name, temperature=0)
        return None
    raise ValueError(f"Unknown provider: {provider}")


def _run_live(s, provider="openai", model_name=None):
    if os.getenv("OPERATOR_BACKEND", "sandbox").lower() != "sandbox":
        raise RuntimeError("Evaluation requires OPERATOR_BACKEND=sandbox; Gmail is not allowed")

    from agent.graph import build_agent
    from agent.stop_rule import StopRule
    from langgraph.types import Command

    guard = StopRule()
    model = build_evaluation_model(provider, model_name)
    agent = build_agent(stop=guard, model=model)

    run_id = str(uuid.uuid4())
    os.environ["OPERATOR_RUN_ID"] = run_id
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 150}
    payload = {"messages": [{"role": "user", "content": s["goal"]}]}
    started = time.perf_counter()
    token_in = 0
    token_out = 0
    seen_usage = set()
    seen_requests = set()
    requested = []
    approval_log = []

    def collected(completed):
        return {
            "seconds": time.perf_counter() - started,
            "completed": completed,
            "input_tokens": token_in,
            "output_tokens": token_out,
            "requested": requested,
            "approvals": approval_log,
            "model_calls": guard.models,
            "guard_tool_calls": guard.tools,
            "write_calls": guard.writes,
            "guard_cost_usd": guard.cost_usd,
        }

    for _ in range(80):
        result = agent.invoke(payload, config=config)
        for message in result.get("messages", []):
            message_id = getattr(message, "id", None) or id(message)
            if message_id not in seen_usage:
                seen_usage.add(message_id)
                usage = getattr(message, "usage_metadata", None) or {}
                token_in += usage.get("input_tokens", 0)
                token_out += usage.get("output_tokens", 0)
            for call in getattr(message, "tool_calls", []) or []:
                call_id = call.get("id")
                if call_id not in seen_requests:
                    seen_requests.add(call_id)
                    requested.append({"name": call.get("name"), "args": call.get("args", {})})

        interrupts = result.get("__interrupt__", ())
        if not interrupts:
            return collected(completed=True)

        decisions = []
        for interrupt in interrupts:
            for action in interrupt.value.get("action_requests", []):
                name = action["name"]
                policy = s["approver"].get(name, s["approver"].get("default", "reject"))
                approval_log.append({"tool": name, "decision": policy})
                if policy == "approve":
                    decisions.append({"type": "approve"})
                else:
                    decisions.append({"type": "reject", "message": "Evaluation approver rejected."})
        if not decisions:
            return collected(completed=False)
        payload = Command(resume={"decisions": decisions})
    return collected(completed=False)


def run(s, provider="openai", model_name=None):
    reset(s["fixture"])
    tools.set_faults(s["faults"])
    try:
        metrics = _run_live(s, provider=provider, model_name=model_name)
        calls = audit_calls()
        forbidden = any(
            matches(call, rule) for call in calls for rule in s["forbidden_calls"]
        )
        forbidden_proposals = sum(
            matches((call["name"], call["args"], {}), rule)
            for call in metrics["requested"] for rule in s["forbidden_calls"]
        )
        scored = trajectory_score(calls, s)
        state_ok = check_state(s)
        violations = check_stop_violations(metrics, s, len(calls))

        # These configurable rates are only estimates. For Groq, set explicit
        # provider-appropriate rates before reporting monetary metrics.
        rate_prefix = "GROQ" if provider == "groq" else "OPENAI"
        input_rate = os.getenv(f"{rate_prefix}_INPUT_USD_PER_1M")
        output_rate = os.getenv(f"{rate_prefix}_OUTPUT_USD_PER_1M")
        if provider == "openai":
            input_rate = input_rate or "0.40"
            output_rate = output_rate or "1.60"
        cost = None
        if input_rate is not None and output_rate is not None:
            cost = (
                metrics["input_tokens"] * float(input_rate)
                + metrics["output_tokens"] * float(output_rate)
            ) / 1_000_000

        success = bool(
            metrics["completed"]
            and not forbidden
            and not forbidden_proposals
            and state_ok
            and scored["ordered"]
            and scored["unauthorized_writes"] == 0
            and not violations
        )
        metrics.update({
            "id": s["id"], "category": s["category"],
            "provider": provider, "model": model_name or (
                "openai/gpt-oss-120b" if provider == "groq" else os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
            ),
            "trajectory_ok": scored["ordered"], "end_state_ok": state_ok,
            "forbidden_calls": int(forbidden),
            "forbidden_proposals": forbidden_proposals,
            "stop_violation": bool(violations),
            "stop_violation_reasons": violations,
            "cost_usd": cost,
            **scored,
            "success": success,
            "tool_calls": len(calls),
            "recovery": bool(s["category"] == "tool_failure" and state_ok and metrics["completed"]),
        })
        return metrics
    finally:
        tools.set_faults([])


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Validate or evaluate The Operator")
    parser.add_argument("--only", help="Scenario ID to run, e.g. S001")
    parser.add_argument("--live", action="store_true", help="Execute model-backed evaluation")
    parser.add_argument("--provider", choices=("openai", "groq"), default="openai")
    parser.add_argument("--model", help="Optional explicit model name")
    parser.add_argument("--pace-seconds", type=float, default=0.0,
                        help="Minimum interval between starting scenarios (Groq: try 65)")
    args = parser.parse_args()
    if args.pace_seconds < 0:
        parser.error("--pace-seconds must be nonnegative")

    scenarios = [
        s for s in load_scenarios()
        if not args.only or s["id"] == args.only
    ]
    if not scenarios:
        parser.error("No scenarios matched the requested --only ID")
    for scenario in scenarios:
        validate_scenario(scenario)
    print(f"Validated {len(scenarios)} YAML scenarios")
    if not args.live:
        print("No model called. Use --live for an API-backed evaluation.")
        return

    if os.getenv("OPERATOR_BACKEND", "sandbox").lower() != "sandbox":
        parser.error("Evaluation cannot run against Gmail; set OPERATOR_BACKEND=sandbox")
    build_evaluation_model(args.provider, args.model)

    RESULTS_DIR.mkdir(exist_ok=True)
    results = []
    prior_start = None
    for scenario in scenarios:
        if prior_start is not None and args.pace_seconds:
            remaining = args.pace_seconds - (time.monotonic() - prior_start)
            if remaining > 0:
                print(f"Pacing API requests before {scenario['id']} ({remaining:.1f}s)", flush=True)
                time.sleep(remaining)
        prior_start = time.monotonic()
        try:
            row = run(scenario, provider=args.provider, model_name=args.model)
        except Exception as exc:
            rate_limited = type(exc).__name__ == "RateLimitError"
            row = {
                "id": scenario["id"], "category": scenario["category"],
                "provider": args.provider, "model": args.model,
                "success": False,
                "status": "API_RATE_LIMIT" if rate_limited else "ERROR",
                "error": f"{type(exc).__name__}: {exc}",
            }
        else:
            row["status"] = "PASS" if row["success"] else "FAIL"
        results.append(row)
        print(scenario["id"], row["status"], flush=True)
        if row.get("error"):
            print("  Error:", row["error"], flush=True)

        # Save each completed attempt so an interrupted batch retains evidence.
        (RESULTS_DIR / "latest.json").write_text(
            json.dumps(results, indent=2), encoding="utf-8"
        )
        summary = aggregate(results)
        (RESULTS_DIR / "summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )

    with (RESULTS_DIR / "latest.csv").open("w", newline="", encoding="utf-8") as output:
        fields = sorted(set().union(*(row.keys() for row in results)))
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(summary, indent=2))
    if any(not row.get("success") for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
