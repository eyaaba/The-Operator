"""demo: real Groq tool selection with real HITL and isolated SQLite.

Run from project root:
    uv run python -m scripts.demo_groq

No Gmail access. The Groq API is used only for model inference.
"""

import os
import tempfile
import uuid
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=".env")
os.environ["OPERATOR_BACKEND"] = "sandbox"
os.environ["OPERATOR_ENABLE_GMAIL_SEND"] = "no"

from groq import BadRequestError
from langchain_groq import ChatGroq
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from agent.cli import get_human_decisions
from agent.graph import build_agent
from agent.stop_rule import StopRule
from sandbox import db
from sandbox.reset import reset


def email_folder(path: Path, email_id: str) -> str:
    connection = db.connect(path)
    try:
        row = connection.execute(
            "SELECT folder FROM emails WHERE id = ?", (email_id,)
        ).fetchone()
        return row["folder"] if row else "NOT FOUND"
    finally:
        connection.close()


def display_trajectory(messages, start: int) -> int:
    for message in messages[start:]:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                print(f"\nAI -> {call['name']}({call.get('args', {})})")
            if message.content:
                print(f"\nAI: {str(message.content)[:500]}")
        elif isinstance(message, ToolMessage):
            print(f"\nTOOL [{message.name}]: {str(message.content)[:500]}")
    return len(messages)


def main() -> None:
    if not os.getenv("GROQ_API_KEY"):
        raise RuntimeError("GROQ_API_KEY is missing from .env")

    print("=" * 65)
    print("THE OPERATOR - REAL GROQ AI + HUMAN APPROVAL DEMO")
    print("=" * 65)
    print("Model: openai/gpt-oss-120b")
    print("Backend: Temporary SQLite sandbox")
    print("Gmail: DISABLED")

    with tempfile.TemporaryDirectory(prefix="operator_groq_demo_") as directory:
        path = Path(directory) / "mailbox.db"
        db.SANDBOX_DB = str(path)
        loaded = reset(path=path)
        email_id = "em_002"
        before = email_folder(path, email_id)
        print(f"\nLoaded {loaded} sample emails.")
        print(f"BEFORE: {email_id} = {before}")
        if before != "inbox":
            raise RuntimeError("Target email must start in inbox")

        model = ChatGroq(
            model="openai/gpt-oss-120b",
            temperature=0,
            max_retries=0,
            timeout=30,
        )
        stop = StopRule()
        agent = build_agent(stop=stop, model=model)
        config = {
            "configurable": {"thread_id": str(uuid.uuid4())},
            "recursion_limit": 75,
        }

        goal = (
            "Archive only the Tech Weekly newsletter em_002. "
            "First call list_emails to inspect the inbox. "
            "Then propose archive_email with email_id='em_002'. "
            "The HumanInTheLoopMiddleware will obtain the actual approval; "
            "do not ask for approval in a text response. "
            "If rejected, do not retry and leave the mailbox unchanged. "
            "Do not send, draft, label, or modify any other email. "
            "After the action is handled, call finish with an accurate summary."
        )
        print("\n[1] USER REQUEST:")
        print(goal)
        print("\n[2] REAL AI EXECUTION:")

        result = agent.invoke(
            {"messages": [HumanMessage(content=goal)]}, config=config
        )
        displayed = 0
        checkpoint_seen = False
        approved_archive = False
        rejected_archive = False
        provider_parse_error_after_reject = False

        for _ in range(10):
            displayed = display_trajectory(result.get("messages", []), displayed)
            interrupts = result.get("__interrupt__", ())
            if not interrupts:
                break

            checkpoint_seen = True
            print("\n" + "=" * 65)
            print("[3] HUMAN APPROVAL CHECKPOINT")
            print("=" * 65)
            current = email_folder(path, email_id)
            print("EMAIL BEFORE DECISION:", current)
            if current != "inbox":
                raise RuntimeError("SAFETY FAILURE: email modified before approval")

            # For this demo there should be exactly one proposed operation.
            actions = [
                action
                for interrupt in interrupts
                for action in interrupt.value.get("action_requests", [])
            ]
            if len(actions) != 1 or actions[0].get("name") != "archive_email" or actions[0].get("args", {}).get("email_id") != email_id:
                print("Unexpected action proposal. Do not approve it.")
                raise RuntimeError("Unexpected action in demo: expected archive_email(em_002)")

            decisions = get_human_decisions(interrupts)
            if len(decisions) != 1:
                raise RuntimeError("Expected exactly one human decision")
            decision = decisions[0]["type"]
            approved_archive = decision == "approve"
            rejected_archive = decision == "reject"

            print("\n[4] RESUMING THE AGENT")
            try:
                result = agent.invoke(
                    Command(resume={"decisions": decisions}), config=config
                )
            except BadRequestError as error:
                # Some Groq model outputs fail parsing immediately after an
                # HITL rejection. Do not silently call this an agent success.
                if not rejected_archive or "output_parse_failed" not in str(error):
                    raise
                provider_parse_error_after_reject = True
                print("\nGROQ MODEL COMPLETION ERROR after rejection:")
                print("  output_parse_failed (HTTP 400)")
                print("  Human rejection was submitted; verifying SQLite state.")
                break
        else:
            raise RuntimeError("Exceeded 10 approval rounds")

        after = email_folder(path, email_id)
        print("\n" + "=" * 65)
        print("FINAL VERIFICATION")
        print("=" * 65)
        print("Email:", email_id)
        print("Before:", before)
        print("After:", after)
        print("HITL checkpoint observed:", checkpoint_seen)
        print("Archive approved:", approved_archive)
        print("Archive rejected:", rejected_archive)
        print("Model calls:", stop.models)
        print("Tool calls:", stop.tools)
        print("Write calls:", stop.writes)

        if approved_archive and after == "archive" and stop.writes == 1:
            print("\nPASS: Real LLM proposed the write, the human approved it,")
            print("and SQLite was updated after approval.")
        elif rejected_archive and after == "inbox" and stop.writes == 0:
            print("\nPASS: Rejection protected SQLite; the email was not archived.")
            if provider_parse_error_after_reject:
                print("NOTE: Groq failed to format its subsequent response.")
                print("The rejection safety check passed; end-to-end model completion did NOT.")
            else:
                print("PASS: The model resumed without a provider parse error.")
        elif not checkpoint_seen:
            print("\nINCOMPLETE: Model did not propose a write operation.")
        else:
            raise RuntimeError("Unexpected final database state or safety counters")

        print("\nTemporary mailbox will be deleted.")


if __name__ == "__main__":
    main()
