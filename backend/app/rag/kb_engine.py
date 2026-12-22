"""Cited versioned RAG knowledge base (hybrid TF-IDF cosine vector retrieval).

- Indexes markdown files with YAML frontmatter (KB-001@v1 SUPERSEDED, KB-001@v2 ACTIVE, etc.).
- Chunks strictly by rule ID heading (## R-XXX-NN: ...).
- Retrieval defaults to ACTIVE versions only so superseded rules are never cited by mistake.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from app.config import KB_DIR
from app.db.database import dumps, loads, new_id, rows_to_dicts, utc_now

_TOKEN_RE = re.compile(r"[\w\u0C00-\u0C7F]+", re.UNICODE)
_RULE_HEADING_RE = re.compile(r"^##\s+([A-Z]+-[A-Z0-9-]+):\s*(.+)$", re.MULTILINE)


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "") if len(t) > 1]


def compute_tf_vector(text: str) -> dict[str, float]:
    tokens = tokenize(text)
    if not tokens:
        return {}
    counts = Counter(tokens)
    total = float(len(tokens))
    return {tok: round(c / total, 6) for tok, c in counts.items()}


def cosine_sim(v1: dict[str, float], v2: dict[str, float]) -> float:
    if not v1 or not v2:
        return 0.0
    common = set(v1.keys()) & set(v2.keys())
    if not common:
        return 0.0
    dot = sum(v1[k] * v2[k] for k in common)
    n1 = math.sqrt(sum(val * val for val in v1.values()))
    n2 = math.sqrt(sum(val * val for val in v2.values()))
    if n1 == 0 or n2 == 0:
        return 0.0
    return dot / (n1 * n2)


def parse_markdown_kb(content: str, fallback_code: str = "KB-CUSTOM") -> tuple[dict[str, Any], list[dict[str, str]]]:
    meta: dict[str, Any] = {
        "doc_code": fallback_code,
        "version": "v1",
        "title": fallback_code,
        "status": "ACTIVE",
        "effective_date": utc_now()[:10],
        "superseded_by": None,
        "simulated": True,
    }
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) == 3:
            parsed = yaml.safe_load(parts[1]) or {}
            meta.update(parsed)
            body = parts[2].strip()

    chunks: list[dict[str, str]] = []
    matches = list(_RULE_HEADING_RE.finditer(body))
    if matches:
        for idx, m in enumerate(matches):
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
            rule_text = body[start:end].strip()
            chunks.append({
                "rule_id": m.group(1).strip(),
                "heading": m.group(2).strip(),
                "content": rule_text,
            })
    else:
        for idx, para in enumerate([p.strip() for p in body.split("\n\n") if len(p.strip()) > 20], start=1):
            chunks.append({
                "rule_id": f"SEC-{idx:02d}",
                "heading": para.splitlines()[0][:80],
                "content": para,
            })
    return meta, chunks


def index_kb_directory(conn: sqlite3.Connection, kb_dir: Path = KB_DIR) -> int:
    """Idempotently load all markdown KB documents and chunks from data/knowledge_base/."""
    count = 0
    for md_file in sorted(kb_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        meta, chunks = parse_markdown_kb(content, fallback_code=md_file.stem.upper())
        upsert_kb_document(conn, meta, content, chunks, file_path=str(md_file))
        count += 1
    return count


def upsert_kb_document(
    conn: sqlite3.Connection,
    meta: dict[str, Any],
    full_content: str,
    chunks: list[dict[str, str]],
    file_path: str = "",
) -> str:
    doc_code = str(meta["doc_code"])
    version = str(meta["version"])
    kb_doc_id = f"{doc_code}@{version}"
    status = str(meta.get("status", "ACTIVE")).upper()
    now = utc_now()

    conn.execute(
        """
        INSERT INTO knowledge_documents (doc_code, title, description, is_simulated, created_at)
        VALUES (?, ?, ?, 1, ?)
        ON CONFLICT(doc_code) DO UPDATE SET title = excluded.title
        """,
        (doc_code, meta.get("title", doc_code), f"Simulated versioned policy document ({doc_code})", now),
    )

    conn.execute(
        """
        INSERT INTO knowledge_versions (
            kb_doc_id, doc_code, version, status, effective_date,
            superseded_by, file_path, full_content, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(kb_doc_id) DO UPDATE SET
            status = excluded.status,
            superseded_by = excluded.superseded_by,
            full_content = excluded.full_content
        """,
        (
            kb_doc_id,
            doc_code,
            version,
            status,
            str(meta.get("effective_date", now[:10])),
            meta.get("superseded_by"),
            file_path,
            full_content,
            now,
        ),
    )

    conn.execute("DELETE FROM knowledge_chunks WHERE kb_doc_id = ?", (kb_doc_id,))
    for ch in chunks:
        chunk_id = f"{kb_doc_id}#{ch['rule_id']}"
        vec = compute_tf_vector(f"{ch['heading']} {ch['content']} {ch['rule_id']}")
        conn.execute(
            """
            INSERT INTO knowledge_chunks (
                chunk_id, kb_doc_id, doc_code, version, rule_id,
                heading, content, embedding_json, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk_id,
                kb_doc_id,
                doc_code,
                version,
                ch["rule_id"],
                ch["heading"],
                ch["content"],
                dumps(vec),
                status,
            ),
        )
    return kb_doc_id


def retrieve_rules(
    conn: sqlite3.Connection,
    query: str,
    top_k: int = 4,
    include_superseded: bool = False,
) -> list[dict[str, Any]]:
    """Retrieve top-k cited policy chunks; strictly excludes SUPERSEDED by default."""
    if include_superseded:
        rows = conn.execute("SELECT * FROM knowledge_chunks").fetchall()
    else:
        rows = conn.execute("SELECT * FROM knowledge_chunks WHERE status = 'ACTIVE'").fetchall()

    q_vec = compute_tf_vector(query)
    q_tokens = set(tokenize(query))

    scored: list[tuple[float, dict[str, Any]]] = []
    for row in rows_to_dicts(rows):
        c_vec = loads(row.get("embedding_json"), {})
        cos = cosine_sim(q_vec, c_vec)
        hay = f"{row['heading']} {row['content']} {row['rule_id']}".lower()
        overlap = sum(1 for t in q_tokens if t in hay) / max(len(q_tokens), 1)
        score = 0.6 * cos + 0.4 * overlap
        if score > 0:
            scored.append((
                score,
                {
                    "chunk_id": row["chunk_id"],
                    "kb_doc_id": row["kb_doc_id"],
                    "doc_code": row["doc_code"],
                    "version": row["version"],
                    "rule_id": row["rule_id"],
                    "heading": row["heading"],
                    "content": row["content"],
                    "status": row["status"],
                    "score": round(score, 4),
                    "citation": f"{row['doc_code']}@{row['version']}#{row['rule_id']}",
                },
            ))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def get_rule_citation(conn: sqlite3.Connection, rule_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM knowledge_chunks WHERE rule_id = ? AND status = 'ACTIVE' LIMIT 1",
        (rule_id,),
    ).fetchone()
    if not row:
        return None
    d = dict(row)
    return {
        "kb_doc_id": d["kb_doc_id"],
        "doc_code": d["doc_code"],
        "version": d["version"],
        "rule_id": d["rule_id"],
        "heading": d["heading"],
        "excerpt": d["content"][:220],
        "citation": f"{d['doc_code']}@{d['version']}#{d['rule_id']}",
    }
