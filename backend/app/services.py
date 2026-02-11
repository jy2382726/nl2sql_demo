from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Iterable

from langchain.chat_models import init_chat_model
from langchain_community.utilities import SQLDatabase
from langchain_experimental.sql import SQLDatabaseChain

from app.db import connection_scope, get_db_path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_session(title: str) -> int:
    with connection_scope() as conn:
        cur = conn.execute(
            "INSERT INTO sessions (title, created_at) VALUES (?, ?)",
            (title, utc_now()),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_sessions() -> list[dict]:
    with connection_scope() as conn:
        rows = conn.execute(
            "SELECT id, title, created_at FROM sessions ORDER BY id DESC"
        ).fetchall()
        return [dict(row) for row in rows]


def get_session(session_id: int) -> dict | None:
    with connection_scope() as conn:
        row = conn.execute(
            "SELECT id, title, created_at FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        return dict(row) if row else None


def delete_session(session_id: int) -> None:
    with connection_scope() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()


def add_message(session_id: int, role: str, content: str) -> int:
    with connection_scope() as conn:
        cur = conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, utc_now()),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_messages(session_id: int) -> list[dict]:
    with connection_scope() as conn:
        rows = conn.execute(
            "SELECT id, session_id, role, content, created_at FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def upsert_summary(session_id: int, summary: str) -> None:
    with connection_scope() as conn:
        conn.execute(
            """
            INSERT INTO summaries (session_id, summary, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET summary = excluded.summary, updated_at = excluded.updated_at
            """,
            (session_id, summary, utc_now()),
        )
        conn.commit()


def get_summary(session_id: int) -> dict | None:
    with connection_scope() as conn:
        row = conn.execute(
            "SELECT session_id, summary, updated_at FROM summaries WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return dict(row) if row else None


def build_prompt(question: str, history: Iterable[dict], summary: str | None) -> str:
    history_lines = []
    for msg in history:
        history_lines.append(f"{msg['role']}: {msg['content']}")
    history_text = "\n".join(history_lines)
    if summary:
        return f"摘要:\n{summary}\n\n历史:\n{history_text}\n\n问题:\n{question}"
    return f"历史:\n{history_text}\n\n问题:\n{question}"


def call_llm(question: str) -> str:
    response = _build_llm().invoke([("user", question)])
    return getattr(response, "content", str(response))


def _get_api_key() -> str:
    import os

    api_key = os.getenv("DASHSCOPE_API_KEY", "").strip().strip('"').strip("'")
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY 未设置")
    return api_key


def _get_model_name() -> str:
    import os

    return os.getenv("LLM_MODEL") or os.getenv("QWEN_MODEL") or "qwen3-max"


def _get_base_url() -> str:
    import os

    return os.getenv("LLM_BASE_URL") or "https://dashscope.aliyuncs.com/compatible-mode/v1"


def generate_sql(question: str) -> str:
    db = SQLDatabase.from_uri(_get_sqlite_uri())
    chain = SQLDatabaseChain.from_llm(
        _build_llm(),
        db,
        verbose=False,
        return_intermediate_steps=True,
    )
    result = chain.invoke({"query": question})
    if isinstance(result, dict):
        sql = _extract_sql(result.get("intermediate_steps") or [])
        if sql:
            return sql
    raise RuntimeError("未生成SQL")


def sanitize_sql(sql: str) -> str:
    lowered = sql.strip().lower()
    if not lowered.startswith("select"):
        raise ValueError("仅允许SELECT语句")
    if ";" in lowered.rstrip(";"):
        raise ValueError("仅允许单条SQL")
    forbidden = ["insert", "update", "delete", "drop", "alter", "create", "attach", "pragma"]
    if any(token in lowered for token in forbidden):
        raise ValueError("检测到危险语句")
    cleaned = sql.strip().rstrip(";")
    if " limit " not in lowered:
        cleaned = f"{cleaned} LIMIT 100"
    return cleaned


def execute_sql(sql: str) -> list[dict]:
    with connection_scope() as conn:
        rows = conn.execute(sql).fetchall()
        return [dict(row) for row in rows]


def generate_chart_spec(rows: list[dict]) -> dict:
    if not rows:
        return {"type": "bar", "title": "无数据", "data": []}
    keys = list(rows[0].keys())
    label_key = keys[0]
    value_key = keys[1] if len(keys) > 1 else keys[0]
    data = [
        {"label": str(row[label_key]), "value": float(row[value_key])}
        for row in rows
        if row.get(value_key) is not None
    ]
    return {"type": "bar", "title": "查询结果", "x": label_key, "y": value_key, "data": data}


def serialize_sse(event: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def get_schema_text() -> str:
    with connection_scope() as conn:
        rows = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        if not rows:
            return "无表结构"
        return "\n".join(f"{row['name']}: {row['sql']}" for row in rows if row["sql"])


def _build_llm():
    return init_chat_model(
        model=_get_model_name(),
        model_provider="openai",
        base_url=_get_base_url(),
        api_key=_get_api_key(),
    )


def _get_sqlite_uri() -> str:
    db_path = get_db_path()
    return f"sqlite:///{db_path.as_posix()}"


def _extract_sql(steps: list) -> str | None:
    for step in steps:
        if isinstance(step, str) and "SQLQuery:" in step:
            return step.split("SQLQuery:", 1)[1].strip()
        if isinstance(step, dict):
            candidate = step.get("sql") or step.get("query")
            if candidate:
                return candidate
    return None
