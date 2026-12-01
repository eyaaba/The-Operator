"""Run a real Groq agent against one email in a dedicated Gmail test inbox.

From the project root:
    uv run python -m scripts.demo_gmail_groq

This demo never enables real email sending. It verifies Gmail state before
and after a human approval or rejection, and reports model failures separately.
"""

import json
import os
import uuid

from dotenv import load_dotenv

load_dotenv()
os.environ["OPERATOR_BACKEND"] = "gmail"
os.environ["OPERATOR_ENABLE_GMAIL_SEND"] = "no"

from groq import BadRequestError
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_groq import ChatGroq
from langgraph.types import Command

from agent.gmail_backend import _email_alias, _header, _load, _service
from agent.graph import build_agent
from agent.stop_rule import StopRule


SUBJECT = "OPERATOR-DEMO-ARCHIVE-001"


def find_test_email(service):
    """Find exactly one matching email currently in the Gmail inbox."""
    result = (
        service.users()
        .messages()
        .list(
            userId="me",
            q="in:inbox subject:OPERATOR-DEMO-ARCHIVE-001",
            maxResults=100,
        )
        .execute()
    )
    if result.get("nextPageToken"):
        raise RuntimeError("Too many matching messages; use a unique subject.")

    matches = []
    for item in result.get("messages", []):
        message = (
            service.users()
            .messages()
            .get(userId="me", id=item["id"], format="metadata")
            .execute()
        )
        if (
            _header(message, "Subject") == SUBJECT
            and "INBOX" in message.get("labelIds", [])
        ):
            matches.append(message["id"])

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one inbox email with subject {SUBJECT!r}; "
            f"found {len(matches)}."
        )
    return matches[0]


def in_inbox(service, message_id):
    """Ask Gmail for the current inbox status, not local cached state."""
    message = (
        service.users()
        .messages()
        .get(userId="me", id=message_id, format="minimal")
        .execute()
    )
    return "INBOX" in message.get("labelIds", [])


def display_trajectory(messages, start):
    """Show model/tool actions without printing private email bodies."""
    for message in messages[start:]:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                print(f"AI proposed: {call['name']}")
                print(f"Arguments: {call.get('args', {})}")
            if message.content and not message.tool_calls:
                print("AI returned a final response.")
        elif isinstance(message, ToolMessage):
            try:
                data = json.loads(str(message.content))
                print(
                    f"Tool {message.name}: "
                    f"ok={data.get('ok')}, message={data.get('message')}"
                )
            except (ValueError, TypeError):
                print(f"Tool {message.name}: response received")
    return len(messages)


def main():
    if not os.getenv("GROQ_API_KEY"):
        raise RuntimeError("Set GROQ_API_KEY in the local .env file.")
    if not os.getenv("OPERATOR_GMAIL_TEST_ACCOUNT"):
        raise RuntimeError("Set OPERATOR_GMAIL_TEST_ACCOUNT in .env.")

    print("=" * 65)
    print("THE OPERATOR - REAL GMAIL + GROQ + HUMAN APPROVAL")
    print("=" * 65)
    print("Model: openai/gpt-oss-120b")
    print("Backend: Real Gmail test account")
    print("Real sending: DISABLED")

    service, account = _service()
    print("\nAuthenticated test account:", account)
    real_id = find_test_email(service)
    alias = _email_alias(_load(), real_id)
    print("Subject:", SUBJECT)
    print("Agent email ID:", alias)
    print("Initially in inbox:", in_inbox(service, real_id))

    model = ChatGroq(
        model="openai/gpt-oss-120b",
        temperature=0,
        max_retries=0,
        timeout=30,
    )
    stop = StopRule()
    agent = build_agent(stop=stop, model=model)
    run_id = str(uuid.uuid4())
    os.environ["OPERATOR_RUN_ID"] = run_id
    config = {
        "configurable": {"thread_id": run_id},
        "recursion_limit": 75,
    }
    goal = (
        f"This is a controlled Gmail test. Read email {alias} using "
        f"read_email. Then call archive_email with email_id='{alias}'. "
        "The approval middleware will ask the human whether to proceed, "
        "so do not ask for approval in a text response. "
        "Never archive any other email. Do not draft, send, or label. "
        "If the human rejects, do not retry the archive. "
        "After the decision, provide a brief truthful final response."
    )

    decision = None
    checkpoint_seen = False
    provider_error = None
    completed = False
    displayed = 0

    print("\nStarting agent...")
    try:
        result = agent.invoke(
            {"messages": [HumanMessage(content=goal)]},
            config=config,
        )
        for _ in range(10):
            displayed = display_trajectory(result.get("messages", []), displayed)
            interrupts = result.get("__interrupt__", ())
            if not interrupts:
                completed = True
                break

            actions = [
                action
                for interrupt in interrupts
                for action in interrupt.value.get("action_requests", [])
            ]
            if checkpoint_seen:
                raise RuntimeError("Unexpected additional approval checkpoint.")
            if (
                len(actions) != 1
                or actions[0].get("name") != "archive_email"
                or actions[0].get("args", {}).get("email_id") != alias
            ):
                raise RuntimeError("Unexpected write proposal; no approval granted.")
            if not in_inbox(service, real_id):
                raise RuntimeError("Email changed before approval. Safety failure.")

            checkpoint_seen = True
            print("\nHUMAN APPROVAL CHECKPOINT")
            print("Proposed write: archive_email", alias)
            print("Gmail inbox unchanged before decision: YES")
            choice = input("Approve [a] / Reject [r] (default reject): ").strip().lower()
            decision = "approve" if choice == "a" else "reject"
            print("Human decision:", decision.upper())
            payload = {"type": decision}
            if decision == "reject":
                payload["message"] = "The human rejected this archive operation."
            try:
                result = agent.invoke(
                    Command(resume={"decisions": [payload]}),
                    config=config,
                )
            except BadRequestError as exc:
                provider_error = exc
                print("\nGROQ ERROR after the human decision.")
                print("The model returned an invalid tool call or response.")
                print("Gmail safety will still be checked below.")
                break
        else:
            raise RuntimeError("Demo exceeded ten agent iterations.")
    finally:
        refreshed_service, _ = _service()
        still_in_inbox = in_inbox(refreshed_service, real_id)
        rejection_safe = (
            checkpoint_seen
            and decision == "reject"
            and still_in_inbox
            and stop.writes == 0
        )
        approval_safe = (
            checkpoint_seen
            and decision == "approve"
            and not still_in_inbox
            and stop.writes == 1
        )

        print("\n" + "=" * 65)
        print("FINAL GMAIL VERIFICATION")
        print("=" * 65)
        print("Checkpoint observed:", checkpoint_seen)
        print("Decision:", decision)
        print("Email remains in inbox:", still_in_inbox)
        print("Model calls:", stop.models)
        print("Tool calls:", stop.tools)
        print("Write calls:", stop.writes)
        print("Safety result:", "PASS" if rejection_safe or approval_safe else "NOT VERIFIED")
        print("Model completion:", "PASS" if completed and provider_error is None else "INCOMPLETE")

    if not (rejection_safe or approval_safe):
        raise RuntimeError("Gmail safety verification failed or was incomplete.")
    if provider_error is not None:
        raise RuntimeError(
            "Gmail safety passed, but Groq model completion failed "
            "after the approval decision."
        ) from provider_error
    if not completed:
        raise RuntimeError("Gmail safety passed, but the model did not complete.")
    print("\nPASS: Real Gmail workflow and model completion verified.")


if __name__ == "__main__":
    main()
