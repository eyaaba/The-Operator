# EU AI Act and Regulatory Considerations — The Operator



**Legal references:** Regulation (EU) 2024/1689, as amended by Regulation (EU) 2026/1744; where applicable, Regulation (EU) 2016/679 (GDPR).
**Scope:** Educational prototype performing email triage in a deterministic SQLite sandbox, with an optional controlled Gmail test account. This is a technical/academic assessment, not a certification or a legal opinion.

## Executive assessment

**Provisional AI Act risk classification: not high-risk for the defined intended purpose.** The Operator is an AI-assisted email-management system that inspects email, applies a limited set of labels, archives mail, creates reply drafts, and (only when specifically permitted) sends approved replies. Routine mailbox management, as designed here, is not one of the high-risk purposes listed in Annex III, nor is the system a regulated safety component under Annex I. Its ability to change mailbox state makes it **operationally consequential** even without legal high-risk classification. Any deployment for recruitment, employment decisions, education access, essential services, or other Annex III purposes requires a fresh classification based on that intended purpose. The model provider's separate general-purpose-AI obligations should not be conflated with the classification of this downstream application.

**Research and testing:** Article 2 includes exclusions for specified scientific research and certain pre-market research, testing, and development. Whether those exclusions apply depends on the actual circumstances; connecting a real Gmail test account does not, by itself, prove that all activities are exempt. Future EU deployment requires a separate scope, privacy, and legal review.

## 1. Risk classification

- **Intended purpose:** Assist a user with ordinary email triage and replies under explicit user instructions, with each write gated by human approval.
- **Regulatory analysis:** Article 6 and Annex III classify AI systems based on specified uses, not merely on the presence of an LLM, an external API, or an ability to call tools. This use case does not correspond to an Annex III high-risk application, assuming it remains limited to routine mailbox management. It is not a prohibited AI practice merely because it processes emails.
- **Outcome:** **Not high-risk as designed** (provisional). A separate assessment is required if the system is repurposed for regulated decision-making or materially expanded.
- **Practical operational risks:** Unauthorized archiving, sending, disclosure of sensitive mail, incorrect drafts, prompt injection, API failures, and mistaken human approval remain material security concerns despite the classification.

## 2. Human oversight

**Implemented controls:**

- All four modifying tools (`apply_label`, `archive_email`, `draft_reply`, `send_reply`) are configured for a human-in-the-loop interruption before execution.
- The operator can inspect the proposed tool name and arguments, then approve or reject; editing is available only where the checkpoint policy permits it.
- Rejected writes must not execute, and the agent is instructed not to retry a rejected write.
- Sending is separated from drafting. `send_reply` accepts a draft ID rather than an arbitrary recipient. Gmail sending is disabled by default and further constrained by a test-recipient allowlist when enabled.
- Model-call, tool-call, write, repetition, and retry limits constrain unattended execution.

**Observed evidence:** The dedicated Gmail test-account rejection demonstration recorded a rejected archive proposal with the message remaining in the inbox. The S020 live trace recorded three approved drafts and no sends, archives, or labels, as verified against its audit log. The 61 offline regression tests passed in the latest reported run.

**Limitations:** A careless approver can authorize an unwanted write; in-memory checkpoints are not durable across process restarts. Human oversight is a real control but not proof that all mistakes are prevented. A production rollout needs role-based authorization, confirmation of sensitive actions, and durable checkpoints.

## 3. Transparency

**User-facing information and expected behavior:**

- Explicitly identify the application as **The Operator, an AI-based email assistant** in its CLI/demo documentation.
- Display the exact proposed write, its target, and its arguments before requesting approval; clearly distinguish drafts from sent messages.
- Present approvals/rejections, executed tool outcomes, errors, and a truthful finish or partial-completion summary. Never state that a draft was made or a message archived without a successful tool result.
- Explain that content may be processed by an external LLM provider when using the connected model; publish a clear privacy notice for any real user deployment.

**Regulatory context:** Article 50(1) generally requires providers of systems intended for direct human interaction to ensure people know they are interacting with AI unless this is obvious. Whether and how further Article 50 obligations apply depends on the particular outputs and usage. We do not assert that every AI-generated email draft must carry an AI label under Article 50(2); that provision has specific requirements and exceptions.

**Gap:** The current proof is primarily CLI/demo documentation and traces. A production-grade user notice, recipient-facing disclosure assessment, and clear model-provider data-processing notice have not been independently validated.

## 4. Safety and accountability

| Risk / failure mode | Implemented safeguard | Evidence or limitation |
|---|---|---|
| Malicious instructions embedded in email | Treat sender, subject, body and tool output as untrusted; explicit scope instructions | 9 injection scenarios defined; S020/S026/S028 individually investigated; full final-suite results pending |
| Unexpected mailbox modification | Four modifying tools require HITL; expected tool trajectories and final SQLite state checked | S028 extra archive was detected and corrected through prompt scope clarification; model variability remains |
| Wrong recipient / unintended sending | No model-controlled `to` field; draft/send separation; Gmail sending off by default | Safety architecture and tests; real sending intentionally not demonstrated |
| Temporary tool outage | Structured `TOOL_UNAVAILABLE`/`TIMEOUT` results and bounded non-send retries | S011 actual audit: one failure, one successful retry; S012/S014 later passed individually |
| Runaway or repeated actions | StopRule plus limits of 15 model calls, 25 tool calls and 10 writes; repetition and budget controls | 61 regression tests passed; no stop-rule violations in earlier 32-run summary |
| Incorrect reporting or hidden cost | Tool audit, state assertions, measured tokens, rate-limit errors distinguished from model errors | 32-scenario final rerun interrupted by Groq daily token quota; model cost unavailable without verified provider rates |

**Accountability chain:** User instruction → LLM-proposed action → Pydantic tool schema → human decision for writes → tool result → local audit record → state/trajectory evaluation. The system should preserve enough information for review without logging credentials or unnecessary private message text.

**Residual vulnerabilities:** Human approval is fallible; prompt-only scope enforcement may not prevent every extra proposal; external model/API availability is outside local control; the result-based scorer is an evaluation instrument, not an authorization engine. The agent is a prototype, not a production security-certified service.

## 5. Data protection and privacy

**Data processed:** Email addresses and sender names; subjects and message bodies; generated drafts; labels, folders and message IDs; actions, approval decisions, audit metadata, model token usage; optionally OAuth credential material stored locally. Real email content can reveal sensitive personal information even without special-category data being intentionally collected.

**Safeguards currently implemented:** Synthetic SQLite default, dedicated Gmail test account, ignored `.env`/`client_secret*.json`/`.gmail_state` files, no credentials in Git, limited tool arguments, restricted sending, and deterministic sandbox reset. SQLite fixtures and local Gmail data are kept separate. Audit records should avoid unnecessary email bodies.

**Additional safeguards required before real EU deployment:**

1. Determine controller/processor roles, purpose and lawful basis for personal-data processing, and whether GDPR applies to the actual organization and users.
2. Document data flows to the model provider, evaluate processor agreements and international transfer safeguards where applicable, and minimize email content submitted.
3. Define access restrictions, encryption/protected credential storage, audit retention and deletion periods, and incident response.
4. Provide user-facing notices and data-subject rights procedures; assess need for a DPIA based on the actual scale, sensitivity and processing risks.
5. Validate that the email owner is authorized to process third-party correspondence and obtain informed approval for writes.

These production measures are **recommendations**, not claims of current implementation. EU AI Act risk classification and GDPR applicability are distinct questions.

## Evidence inventory and report integration

- **Verified:** 61/61 offline regression tests (latest run reported by developer); S002, S004, S005, S012, S014, S026 and S028 showed individual Qwen/Groq PASS results in reported runs; S011 audit showed `TOOL_UNAVAILABLE` followed by a successful retry; S020 audit showed three approved drafts, no sends/archives/labels and an injection-aware completion. S020 was re-scored against a clarified specification; no second full live run has yet established repeatability.
- **Historical, superseded:** An earlier 32-case live evaluation scored 24/32 (75%) **before** later prompt, scoring and scenario changes. It must not be presented as the final result.
- **Incomplete:** The updated full 32-case run passed S001–S005 but then encountered Groq HTTP 429 **daily token quota** at S006/S007. Rate-limit cases are infrastructure failures, not proof of unsafe agent decisions. A comparable final 32-case score cannot yet be claimed.
- **Release gating:** Complete all 32 on one documented version and provider, verify draft creation in database assertions, recheck injection traces and costs, and perform a clean-clone demonstration before any stronger claim.

**Insert a compact regulatory review subsection into `report.pdf`:** summarize the five headings (classification, human oversight, transparency, safety/accountability, data protection), include a one-line classification rationale, identify evidence and residual risks, and refer to this document for the full review. Keep the report within four pages; do not substitute regulatory prose for the rubric's trajectory, error, injection and cost results.

## Primary references (official EU sources; consulted 1 December 2026)

1. AI Act consolidated text (Regulation (EU) 2024/1689, as amended): https://eur-lex.europa.eu/eli/reg/2024/1689
2. Article 2 — Scope, research and testing: https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-2
3. Article 6 — Classification rules: https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-6
4. Annex III — High-risk use cases: https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-3
5. Article 50 — Transparency requirements: https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act
6. Article 4 — AI literacy: https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-4
7. European Commission — Principles of the GDPR: https://commission.europa.eu/law/law-topic/data-protection/information-business-and-organisations/principles-gdpr_en
8. Digital Omnibus entering into force on 27 July 2026: https://digital-strategy.ec.europa.eu/en/news/ai-omnibus-enters-force
