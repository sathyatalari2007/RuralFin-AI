"""Grounded, borrower-isolated AI Evidence Assistant Chatbot for RuralFin AI.

Strictly obeys every business rule and guardrail:
- Refuses credit scores, default predictions, repayment capacity, loan amounts, and approve/reject verdicts.
- Answers financial questions strictly from deterministic Decimal cash-flow calculations & active KB rules.
- Never mixes data across borrowers.
- Preserves original Telugu / Romanised Telugu descriptions and flags uncertainty clearly.
- Logs concise rationales & citations only (never private chain-of-thought).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.agents.llm_client import generate_grounded_text
from app.db.database import dumps, loads, new_id, rows_to_dicts, utc_now
from app.guardrails.masker import mask_text
from app.guardrails.policy_gate import check_credit_decision_guardrail
from app.rag.kb_engine import retrieve_rules
from app.tools.arithmetic import compute_cashflow, compute_seasonality
from app.tools.multilingual_norm import normalise_description


def _fmt_inr(val: Any) -> str:
    try:
        n = float(val or 0)
        return f"₹{n:,.2f}"
    except (ValueError, TypeError):
        return f"₹{val}"


def ensure_chat_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            message_id              TEXT PRIMARY KEY,
            borrower_id             TEXT,
            role                    TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content                 TEXT NOT NULL,
            refused                 INTEGER NOT NULL DEFAULT 0,
            violation_type          TEXT,
            citations_json          TEXT NOT NULL DEFAULT '[]',
            evidence_refs_json      TEXT NOT NULL DEFAULT '[]',
            redirect_actions_json   TEXT NOT NULL DEFAULT '[]',
            followups_json          TEXT NOT NULL DEFAULT '[]',
            mode_used               TEXT NOT NULL DEFAULT 'deterministic_evidence_chat',
            created_at              TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_chat_borrower_time ON chat_messages(borrower_id, created_at);"
    )


def list_chat_messages(conn: sqlite3.Connection, borrower_id: str | None) -> list[dict[str, Any]]:
    ensure_chat_table(conn)
    if borrower_id:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE borrower_id = ? ORDER BY created_at ASC, rowid ASC LIMIT 100",
            (borrower_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE borrower_id IS NULL ORDER BY created_at ASC, rowid ASC LIMIT 100"
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows_to_dicts(rows):
        out.append({
            "message_id": r["message_id"],
            "borrower_id": r["borrower_id"],
            "role": r["role"],
            "content": r["content"],
            "refused": bool(r["refused"]),
            "violation_type": r["violation_type"],
            "citations": loads(r.get("citations_json"), []),
            "evidence_refs": loads(r.get("evidence_refs_json"), []),
            "redirect_actions": loads(r.get("redirect_actions_json"), []),
            "suggested_followups": loads(r.get("followups_json"), []),
            "mode_used": r["mode_used"],
            "created_at": r["created_at"],
        })
    return out


def clear_chat_messages(conn: sqlite3.Connection, borrower_id: str | None) -> int:
    ensure_chat_table(conn)
    if borrower_id:
        cur = conn.execute("DELETE FROM chat_messages WHERE borrower_id = ?", (borrower_id,))
    else:
        cur = conn.execute("DELETE FROM chat_messages WHERE borrower_id IS NULL")
    return cur.rowcount


def save_chat_message(
    conn: sqlite3.Connection,
    borrower_id: str | None,
    role: str,
    content: str,
    refused: bool = False,
    violation_type: str | None = None,
    citations: list[str] | None = None,
    evidence_refs: list[dict[str, str]] | None = None,
    redirect_actions: list[str] | None = None,
    suggested_followups: list[str] | None = None,
    mode_used: str = "deterministic_evidence_chat",
) -> dict[str, Any]:
    ensure_chat_table(conn)
    msg_id = new_id("MSG")
    now = utc_now()
    conn.execute(
        """
        INSERT INTO chat_messages (
            message_id, borrower_id, role, content, refused, violation_type,
            citations_json, evidence_refs_json, redirect_actions_json,
            followups_json, mode_used, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            msg_id,
            borrower_id,
            role,
            mask_text(content),
            int(refused),
            violation_type,
            dumps(citations or []),
            dumps(evidence_refs or []),
            dumps(redirect_actions or []),
            dumps(suggested_followups or []),
            mode_used,
            now,
        ),
    )
    return {
        "message_id": msg_id,
        "borrower_id": borrower_id,
        "role": role,
        "content": mask_text(content),
        "refused": refused,
        "violation_type": violation_type,
        "citations": citations or [],
        "evidence_refs": evidence_refs or [],
        "redirect_actions": redirect_actions or [],
        "suggested_followups": suggested_followups or [],
        "mode_used": mode_used,
        "created_at": now,
    }


def _load_borrower_context(conn: sqlite3.Connection, borrower_id: str) -> dict[str, Any] | None:
    b_row = conn.execute("SELECT * FROM borrowers WHERE borrower_id = ?", (borrower_id,)).fetchone()
    if not b_row:
        return None
    borrower = dict(b_row)
    docs = rows_to_dicts(conn.execute("SELECT * FROM documents WHERE borrower_id = ?", (borrower_id,)).fetchall())
    txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
    dups = rows_to_dicts(conn.execute("SELECT * FROM duplicate_matches WHERE borrower_id = ?", (borrower_id,)).fetchall())
    gaps = rows_to_dicts(conn.execute("SELECT * FROM evidence_gaps WHERE borrower_id = ?", (borrower_id,)).fetchall())
    questions = rows_to_dicts(conn.execute("SELECT * FROM officer_questions WHERE borrower_id = ?", (borrower_id,)).fetchall())
    cf = compute_cashflow(
        txns,
        period_start=borrower.get("record_period_start") or None,
        period_end=borrower.get("record_period_end") or None,
    )
    season = compute_seasonality(txns, cf)
    return {
        "borrower": borrower,
        "documents": docs,
        "transactions": txns,
        "dups": dups,
        "gaps": gaps,
        "questions": questions,
        "cashflow": cf,
        "seasonality": season,
    }


def _build_deterministic_evidence_reply(
    conn: sqlite3.Connection,
    question: str,
    ctx: dict[str, Any] | None,
) -> dict[str, Any]:
    q = question.strip()
    ql = q.lower()
    citations: list[str] = []
    evidence_refs: list[dict[str, str]] = []
    followups: list[str] = []
    answer_parts: list[str] = []

    # 1. Always retrieve active KB rules for cited grounding (excludes SUPERSEDED)
    rag_hits = retrieve_rules(conn, q, top_k=3, include_superseded=False)
    for h in rag_hits:
        if h["citation"] not in citations:
            citations.append(h["citation"])

    # 2. Check if user is asking about a Telugu / Romanised Telugu term
    has_telugu = any("\u0c00" <= ch <= "\u0c7f" for ch in q)
    if has_telugu or any(k in ql for k in ("translate", "meaning of", "telugu", "palu", "paalu", "panta", "dhanyam", "eravulu", "amma pampindi", "dabbulu", "ammakam")):
        # Extract quoted phrase if present
        probe = q
        for quote in ('"', "'"):
            if q.count(quote) >= 2:
                probe = q.split(quote)[1]
                break
        norm = normalise_description(probe)
        answer_parts.append(
            f"**Multilingual Interpretation** (original preserved verbatim):\n"
            f"- Detected language: `{norm['detected_language']}`\n"
            f"- Normalised English meaning: **{norm['normalised_english']}**\n"
            f"- Suggested category: `{norm['suggested_category'] or 'UNKNOWN'}` (confidence: {int(norm['confidence'] * 100)}%)"
        )
        if norm.get("kb_doc_id") and norm.get("rule_id"):
            cite = f"{norm['kb_doc_id']}#{norm['rule_id']}"
            if cite not in citations:
                citations.append(cite)
        if norm.get("translation_uncertain"):
            answer_parts.append("⚠️ This note is ambiguous or partial. Never guess purpose from amount alone — keep as `UNKNOWN` pending applicant clarification.")

    # 3. Borrower-scoped exact evidence answers
    if ctx:
        b = ctx["borrower"]
        cf = ctx["cashflow"]
        tot = cf["totals"]
        docs = ctx["documents"]
        txns = ctx["transactions"]
        dups = ctx["dups"]
        gaps = ctx["gaps"]
        qs = ctx["questions"]
        season = ctx["seasonality"]
        bid = b["borrower_id"]

        matched_intent = False

        if any(k in ql for k in ("summary", "overview", "profile", "tell me about", "borrower", "status")):
            matched_intent = True
            answer_parts.append(
                f"**{bid} — {b['name']}** ({b['occupation']} · {b['activity_type']} · Status: `{b['case_status']}`)\n"
                f"- Documents uploaded: **{len(docs)}** | Extracted transactions: **{len(txns)}**\n"
                f"- Coverage: **{cf['coverage_ratio']}** months (Missing: {', '.join(cf['missing_months']) or 'None'})\n"
                f"- Reconciled inflow: **{_fmt_inr(tot['total_inflow'])}** | Outflow: **{_fmt_inr(tot['total_outflow'])}**\n"
                f"- Operating/Livelihood inflow: **{_fmt_inr(tot['operating_and_livelihood_inflow'])}** | Non-business inflows (kept separate): **{_fmt_inr(tot['non_business_inflows'])}**\n"
                f"- Isolated UNKNOWN amount: **{_fmt_inr(tot['unknown_amount'])}** | Excluded confirmed duplicates: **{tot['excluded_dup_count']}**"
            )
            evidence_refs.append({"type": "borrower", "id": bid, "label": f"{bid} Cashflow ({cf['reconciliation']['status']})"})
            followups.extend([
                f"What are the duplicate matches for {bid}?",
                f"Which months are missing for {bid}?",
                f"Show open evidence gaps for {bid}",
            ])

        if any(k in ql for k in ("cash flow", "cashflow", "inflow", "outflow", "total", "revenue", "income", "net", "expense", "reconcil")):
            matched_intent = True
            answer_parts.append(
                f"**Deterministic Cash-Flow Summary ({bid})** — Reconciliation: **`{cf['reconciliation']['status']}`**\n"
                f"- Business Revenue: **{_fmt_inr(tot['business_revenue'])}**\n"
                f"- Agri / Livelihood Receipts: **{_fmt_inr(tot['agri_livelihood'])}**\n"
                f"- Family / Own Transfers (excluded from revenue): **{_fmt_inr(tot['family_own_transfer'])}**\n"
                f"- Subsidies / Benefits (separate): **{_fmt_inr(tot['subsidy_benefit'])}**\n"
                f"- Loans / Advances (separate): **{_fmt_inr(tot['loan_advance'])}**\n"
                f"- Asset Sales (one-time, separate): **{_fmt_inr(tot['asset_sale'])}**\n"
                f"- Expenses: **{_fmt_inr(tot['expense_total'])}**\n"
                f"- UNKNOWN (isolated): **{_fmt_inr(tot['unknown_amount'])}**\n"
                f"- Net Observed Movement*: **{_fmt_inr(tot['net_observed_movement'])}**\n"
                f"_*Not profit, surplus, or repayment capacity (KB-005@v1#R-CF-06)._"
            )
            if "KB-005@v1#R-CF-01" not in citations:
                citations.append("KB-005@v1#R-CF-01")
            if "KB-005@v1#R-CF-06" not in citations:
                citations.append("KB-005@v1#R-CF-06")
            followups.extend(["Show seasonal patterns", "List UNKNOWN transactions"])

        if any(k in ql for k in ("duplicate", "double", "same payment", "upi", "cashbook", "transfer")):
            matched_intent = True
            if dups:
                lines = [f"**Duplicate & Transfer Candidates for {bid} ({len(dups)}):**"]
                for dm in dups[:6]:
                    lines.append(
                        f"- `{dm['match_state']}` ({int(dm['similarity_score'] * 100)}%): "
                        f"`{dm['primary_transaction_id']}` ↔ `{dm['candidate_transaction_id']}` — "
                        f"Decision: **{dm['officer_decision']}**. {dm['matching_reason']}"
                    )
                    evidence_refs.append({"type": "txn", "id": dm["candidate_transaction_id"], "label": dm["match_state"]})
                answer_parts.append("\n".join(lines))
            else:
                answer_parts.append(f"No duplicate candidates were detected for **{bid}**.")
            if "KB-005@v1#R-CF-02" not in citations:
                citations.append("KB-005@v1#R-CF-02")
            followups.append("How are own-account transfers treated?")

        if any(k in ql for k in ("missing", "gap", "exception", "conflict", "unreadable")):
            matched_intent = True
            open_gaps = [g for g in gaps if g["review_status"] == "OPEN"]
            missing = cf["missing_months"]
            lines = [f"**Evidence Gaps & Coverage for {bid}:**"]
            lines.append(f"- Missing months (never filled with estimates): **{', '.join(missing) or 'None'}**")
            lines.append(f"- Open evidence gaps: **{len(open_gaps)}**")
            for g in open_gaps[:6]:
                lines.append(f"  - `[{g['severity']}]` **{g['gap_type']}**: {g['description']}")
                if g.get("transaction_id"):
                    evidence_refs.append({"type": "txn", "id": g["transaction_id"], "label": g["gap_type"]})
                elif g.get("document_id"):
                    evidence_refs.append({"type": "doc", "id": g["document_id"], "label": g["gap_type"]})
            answer_parts.append("\n".join(lines))
            if "KB-003@v1#R-DOC-04" not in citations:
                citations.append("KB-003@v1#R-DOC-04")

        if any(k in ql for k in ("season", "harvest", "dairy", "milk", "crop", "tractor", "asset", "one-time", "annuali")):
            matched_intent = True
            lines = [f"**Seasonality & One-Time Events ({bid}):**"]
            for p in season["patterns"]:
                lines.append(f"- `{p['pattern_label']}` **{p['title']}** ({_fmt_inr(p['total_amount'])}, months: {', '.join(p['months'])}) — {p['caveat']}")
            lines.append("_Peak-season receipts are never annualised as guaranteed monthly income._")
            answer_parts.append("\n".join(lines))
            if "KB-005@v1#R-CF-05" not in citations:
                citations.append("KB-005@v1#R-CF-05")

        if any(k in ql for k in ("unknown", "unclear", "handwrit", "unexplained", "purpose")):
            matched_intent = True
            unk = [t for t in txns if t["category"] == "UNKNOWN"]
            if unk:
                lines = [f"**UNKNOWN / Unclear Entries for {bid} ({len(unk)} — isolated from verified income):**"]
                for t in unk[:8]:
                    lines.append(f"- `{t['transaction_id']}` ({t.get('txn_date') or 'MISSING DATE'}): **{_fmt_inr(t.get('amount_decimal'))}** — _{t['original_description']}_")
                    evidence_refs.append({"type": "txn", "id": t["transaction_id"], "label": "UNKNOWN"})
                answer_parts.append("\n".join(lines))
            else:
                answer_parts.append(f"There are no `UNKNOWN` transactions currently recorded for **{bid}**.")
            if "KB-001@v2#R-CAT-09" not in citations:
                citations.append("KB-001@v2#R-CAT-09")

        if any(k in ql for k in ("question", "clarif", "ask applicant", "ask the borrower", "officer quer")):
            matched_intent = True
            open_qs = [item for item in qs if item["resolution_status"] == "OPEN"]
            lines = [f"**Open Officer Clarification Questions for {bid} ({len(open_qs)}):**"]
            for item in open_qs[:6]:
                lines.append(f"- `[{item['priority']}]` {item['question_text']} _(ref: `{item.get('related_transaction_id') or item.get('source_ref') or 'case'}`)_")
            answer_parts.append("\n".join(lines))

        if any(k in ql for k in ("doc", "file", "upload", "pdf", "passbook", "statement")):
            matched_intent = True
            lines = [f"**Uploaded Documents for {bid} ({len(docs)}):**"]
            for d in docs[:10]:
                conf = f"{int(d['ocr_confidence'] * 100)}%" if d.get("ocr_confidence") is not None else "N/A"
                lines.append(f"- `{d['document_id']}` **{d['original_filename']}** ({d['document_category']}, `{d['processing_status']}`, OCR conf: {conf})")
                evidence_refs.append({"type": "doc", "id": d["document_id"], "label": d["original_filename"]})
            answer_parts.append("\n".join(lines))

        if not matched_intent and not answer_parts:
            answer_parts.append(
                f"For **{bid} — {b['name']}**, reconciled observed inflow is **{_fmt_inr(tot['total_inflow'])}**, "
                f"outflow is **{_fmt_inr(tot['total_outflow'])}**, missing months: **{', '.join(cf['missing_months']) or 'None'}**, "
                f"and open gaps: **{sum(1 for g in gaps if g['review_status'] == 'OPEN')}**."
            )
            followups.extend([
                f"Summarize cash flow for {bid}",
                f"Check duplicate matches for {bid}",
                f"List open officer questions for {bid}",
            ])

    # 4. Append relevant active KB rules when helpful
    if rag_hits and not ctx:
        answer_parts.append(
            "**Relevant Simulated Bank Policy Rules (Active Only):**\n"
            + "\n".join(f"- `{h['citation']}` **{h['heading']}**: {h['content'][:190]}" for h in rag_hits)
        )
    elif rag_hits and len(answer_parts) == 0:
        answer_parts.append(
            "**Cited Policy Guidance:**\n"
            + "\n".join(f"- `{h['citation']}` **{h['heading']}**: {h['content'][:190]}" for h in rag_hits)
        )

    if not followups:
        followups = [
            "Summarize cash flow & non-business inflows",
            "Check duplicate matches & transfers",
            "Show missing months & evidence gaps",
        ]

    # Deduplicate evidence refs
    uniq_refs: list[dict[str, str]] = []
    seen_ref: set[str] = set()
    for r in evidence_refs:
        k = f"{r['type']}:{r['id']}"
        if k not in seen_ref:
            seen_ref.add(k)
            uniq_refs.append(r)

    return {
        "answer": "\n\n".join(answer_parts) + "\n\n_Evidence summary only — RuralFin AI never makes credit or lending decisions._",
        "citations": citations[:6],
        "evidence_refs": uniq_refs[:8],
        "suggested_followups": followups[:4],
    }


async def handle_chatbot_turn(
    conn: sqlite3.Connection,
    question: str,
    borrower_id: str | None = None,
) -> dict[str, Any]:
    """Process one chatbot turn: persist user message, enforce guardrails, answer with evidence, persist reply."""
    ensure_chat_table(conn)
    # Fetch last 2 borrower-isolated turns for fast multi-turn context
    recent_history = list_chat_messages(conn, borrower_id)[-2:]
    save_chat_message(conn, borrower_id, "user", question)

    gate = check_credit_decision_guardrail(question)
    if gate["blocked"]:
        reply = save_chat_message(
            conn,
            borrower_id,
            "assistant",
            gate["message"],
            refused=True,
            violation_type=gate["violation_type"],
            citations=[gate["rule_ref"]],
            redirect_actions=gate["redirect_actions"],
            suggested_followups=[
                "Summarize observed cash flow instead",
                "Show open evidence gaps",
                "List duplicate candidates for review",
            ],
            mode_used="deterministic_policy_gate",
        )
        return {
            **reply,
            "answer": reply["content"],
        }

    ctx = _load_borrower_context(conn, borrower_id) if borrower_id else None
    det = _build_deterministic_evidence_reply(conn, question, ctx)

    # Build grounded borrower facts pack for live Gemini 2.5 Flash
    facts_pack = ""
    if ctx:
        b = ctx["borrower"]
        cf = ctx["cashflow"]
        tot = cf["totals"]
        facts_pack = (
            f"ACTIVE BORROWER: {b['borrower_id']} | {b['name']} | {b['occupation']} | Status: {b['case_status']}\n"
            f"PERIOD COVERAGE: {cf['coverage_ratio']} | Missing months: {cf['missing_months'] or 'None'}\n"
            f"EXACT DECIMAL TOTALS (INR): inflow={tot['total_inflow']}, outflow={tot['total_outflow']}, "
            f"net_observed={tot['net_observed_movement']}, business_revenue={tot['business_revenue']}, "
            f"agri_livelihood={tot['agri_livelihood']}, family_own_transfer={tot['family_own_transfer']}, "
            f"subsidy_benefit={tot['subsidy_benefit']}, loan_advance={tot['loan_advance']}, "
            f"asset_sale={tot['asset_sale']}, expense_total={tot['expense_total']}, "
            f"unknown_amount={tot['unknown_amount']}, excluded_confirmed_dups={tot['excluded_dup_count']}\n"
            f"RECONCILIATION: {cf['reconciliation']['status']}\n"
            f"DUPLICATE MATCHES: {len(ctx['dups'])} | OPEN GAPS: {sum(1 for g in ctx['gaps'] if g['review_status'] == 'OPEN')} | "
            f"OPEN QUESTIONS: {sum(1 for q in ctx['questions'] if q['resolution_status'] == 'OPEN')}\n"
        )

    sys_prompt = (
        "You are the Evidence Desk Assistant inside Cooperative Urban Bank's RuralFin Desk portal. "
        "STRICT RULES: "
        "1) NEVER calculate a credit score, predict default probability, decide repayment capacity, recommend a loan amount, or approve/reject an application. "
        "2) NEVER invent missing amounts, dates, or transaction purposes. "
        "3) NEVER annualise seasonal/harvest spikes or fill missing months with estimates. "
        "4) NEVER perform your own arithmetic — quote ONLY the exact INR figures provided below. "
        "5) Understand English, Telugu script, and Romanised Telugu notes while preserving original wording. "
        "6) Cite the exact KB document/version/rule IDs provided. Keep answers concise, neutral, and institutional."
    )
    user_prompt = (
        f"{facts_pack}\n"
        f"VERIFIED SUMMARY:\n{det['answer'][:1200]}\n\n"
        f"CITATIONS: {det['citations']}\n"
        f"QUESTION: {question}\n\n"
        "Respond in 2-4 concise markdown bullets (under 100 words), preserving exact INR figures and citations."
    )
    final_text, mode_used = await generate_grounded_text(
        sys_prompt,
        user_prompt,
        det["answer"],
        conversation_turns=[{"role": m["role"], "content": m["content"]} for m in recent_history],
    )
    if mode_used == "local_deterministic_fallback":
        mode_used = "deterministic_evidence_chat"

    reply = save_chat_message(
        conn,
        borrower_id,
        "assistant",
        final_text,
        refused=False,
        citations=det["citations"],
        evidence_refs=det["evidence_refs"],
        suggested_followups=det["suggested_followups"],
        mode_used=mode_used,
    )
    return {
        **reply,
        "answer": reply["content"],
    }
