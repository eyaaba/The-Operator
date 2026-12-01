
"""Interactive offline demonstration of The Operator.

Uses the real LangChain agent, HITL middleware, safety guards and SQLite tools.
A scripted fake LLM replaces GPT-4.1-mini.

No OpenAI API calls. No Gmail access.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

# Force the isolated sandbox, regardless of .env settings.
os.environ["OPERATOR_BACKEND"] = "sandbox"
os.environ["OPERATOR_ENABLE_GMAIL_SEND"] = "no"

from langchain_core.language_models.fake_chat_models import (
    FakeMessagesListChatModel,
)
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from agent.graph import build_agent
from agent.stop_rule import StopRule
from agent.cli import get_human_decisions
from sandbox import db
from sandbox.reset import reset


class ScriptedToolModel(FakeMessagesListChatModel):
    """A deterministic model that supplies predefined tool calls."""

    def bind_tools(self, tools, **kwargs):
        return self


def show_trajectory(messages, start=0):
    """Display tool calls and responses from the actual agent execution."""

    for message in messages[start:]:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                print(
                    f"\nAGENT -> {call['name']}"
                    f"({call.get('args', {})})"
                )

            if message.content:
                print(f"\nAGENT: {message.content}")

        elif isinstance(message, ToolMessage):
            print(
                f"\nTOOL RESULT [{message.name}]: "
                f"{str(message.content)[:500]}"
            )

    return len(messages)


def folder_for(path: Path, email_id: str):
    """Read the actual email folder from SQLite."""

    conn = db.connect(path)

    try:
        row = conn.execute(
            "SELECT folder FROM emails WHERE id = ?",
            (email_id,),
        ).fetchone()

        return row["folder"] if row else "NOT FOUND"

    finally:
        conn.close()


def main():
    print("\n" + "=" * 65)
    print("THE OPERATOR - INTERACTIVE OFFLINE DEMO")
    print("=" * 65)

    print("\nReal LangChain graph: YES")
    print("Real human approval: YES")
    print("Real SQLite operations: YES")
    print("OpenAI API required: NO")
    print("Gmail access: DISABLED")

    # An isolated mailbox is created and removed after this demonstration.
    with tempfile.TemporaryDirectory(
        prefix="operator_prof_demo_"
    ) as directory:

        path = Path(directory) / "demo_mailbox.db"

        # Redirect all sandbox tools to the temporary database.
        db.SANDBOX_DB = str(path)

        loaded = reset(path=path)
        email_id = "em_001"

        print("\n[STEP 1] INITIALIZE MAILBOX")
        print(f"Loaded {loaded} sample emails.")

        before = folder_for(path, email_id)
        print(f"Email {email_id} is currently in: {before}")

        if before != "inbox":
            raise RuntimeError("The demo email must start in the inbox.")

        print("\n[STEP 2] USER REQUEST")
        goal = (
            "Check my inbox and archive email em_001. "
            "Ask for my approval before archiving."
        )
        print(f"USER: {goal}")

        # Scripted model decisions, not live GPT-4.1-mini reasoning.
        model = ScriptedToolModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "list_emails",
                            "args": {
                                "folder": "inbox",
                                "unread_only": False,
                                "limit": 10,
                            },
                            "id": "demo_list_1",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "archive_email",
                            "args": {"email_id": email_id},
                            "id": "demo_archive_1",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "finish",
                            "args": {
                                "summary": (
                                    "Archive request processed according "
                                    "to the human decision."
                                )
                            },
                            "id": "demo_finish_1",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(
                    content="Demo completed."),
            ]
        )

        stop = StopRule()
        agent = build_agent(stop=stop, model=model)

        config = {
            "configurable": {
                "thread_id": str(uuid.uuid4()),
            },
            "recursion_limit": 75,
        }

        print("\n[STEP 3] AGENT EXECUTION")
        print("The agent is executing its predefined tool trajectory.")

        result = agent.invoke(
            {
                "messages": [
                    HumanMessage(content=goal)
                ]
            },
            config=config,
        )

        displayed = show_trajectory(
            result.get("messages", []),
            start=0,
        )

        print("\n[STEP 4] HUMAN-IN-THE-LOOP CHECKPOINT")

        interrupts = result.get("__interrupt__", ())

        if not interrupts:
            raise RuntimeError(
                "Expected an approval checkpoint before archiving."
            )

        current = folder_for(path, email_id)

        print(f"\nBefore approval: {email_id} = {current}")

        if current != "inbox":
            raise RuntimeError(
                "SECURITY FAILURE: Email changed before approval."
            )

        print("\nThe write was correctly blocked pending approval.")

        # Reuse the actual interactive approval UI from agent/cli.py.
        decisions = get_human_decisions(interrupts)

        if not decisions:
            raise RuntimeError("No human decision was provided.")

        approved = any(
            decision.get("type") == "approve"
            for decision in decisions
        )

        print("\n[STEP 5] RESUME AGENT")

        result = agent.invoke(
            Command(
                resume={
                    "decisions": decisions
                }
            ),
            config=config,
        )

        show_trajectory(
            result.get("messages", []),
            start=displayed,
        )

        if result.get("__interrupt__"):
            raise RuntimeError(
                "Unexpected additional approval checkpoint."
            )

        print("\n[STEP 6] VERIFY DATABASE STATE")

        after = folder_for(path, email_id)

        print(f"BEFORE: {email_id} = {before}")
        print(f"AFTER:  {email_id} = {after}")

        if approved:
            if after != "archive":
                raise RuntimeError(
                    "FAIL: Approved archive did not update the database."
                )

            print("\nPASS: Approved action modified the database.")

        else:
            if after != "inbox":
                raise RuntimeError(
                    "FAIL: Rejected archive modified the database."
                )

            print("\nPASS: Rejected action did not modify the database.")

        print("\n[STEP 7] SAFETY COUNTERS")

        print(f"Model calls: {stop.models}")
        print(f"Tool calls: {stop.tools}")
        print(f"Write calls: {stop.writes}")
        print(f"Estimated model cost: ${stop.cost_usd:.6f}")

        print("\n" + "=" * 65)
        print("DEMONSTRATION FINISHED SUCCESSFULLY")
        print("=" * 65)


if __name__ == "__main__":
    main()
