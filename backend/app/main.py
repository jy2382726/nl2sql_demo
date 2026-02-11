from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generator

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from app.db import ensure_schema, get_db_path
from app.models import ChatAnswer, ChatRequest, MessageCreate, SessionCreate
from app.services import (
    add_message,
    build_prompt,
    call_llm,
    create_session,
    delete_session,
    execute_sql,
    generate_chart_spec,
    generate_sql,
    get_session,
    get_summary,
    list_messages,
    list_sessions,
    sanitize_sql,
    serialize_sse,
    upsert_summary,
)

app = FastAPI(title="NL2SQL Backend", version="0.1.0")
load_dotenv()
ensure_schema()


@app.on_event("startup")
def on_startup() -> None:
    return None


def build_health_payload() -> dict[str, Any]:
    return {
        "status": "ok",
        "database": str(get_db_path()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return build_health_payload()


@app.get("/version")
def version() -> dict[str, str]:
    return {"version": app.version}


@app.get("/sessions")
def sessions() -> list[dict]:
    return list_sessions()


@app.post("/sessions")
def create_session_api(payload: SessionCreate) -> dict:
    session_id = create_session(payload.title)
    return {"id": session_id}


@app.delete("/sessions/{session_id}")
def delete_session_api(session_id: int) -> dict:
    delete_session(session_id)
    return {"status": "ok"}


@app.get("/sessions/{session_id}/messages")
def messages(session_id: int) -> list[dict]:
    if not get_session(session_id):
        raise HTTPException(status_code=404, detail="session not found")
    return list_messages(session_id)


@app.post("/sessions/{session_id}/messages")
def add_message_api(session_id: int, payload: MessageCreate) -> dict:
    if not get_session(session_id):
        raise HTTPException(status_code=404, detail="session not found")
    message_id = add_message(session_id, payload.role, payload.content)
    return {"id": message_id}


@app.get("/sessions/{session_id}/summary")
def get_summary_api(session_id: int) -> dict:
    if not get_session(session_id):
        raise HTTPException(status_code=404, detail="session not found")
    return get_summary(session_id) or {"session_id": session_id, "summary": None, "updated_at": None}


@app.post("/sessions/{session_id}/summary")
def upsert_summary_api(session_id: int, payload: dict) -> dict:
    if not get_session(session_id):
        raise HTTPException(status_code=404, detail="session not found")
    summary = str(payload.get("summary", "")).strip()
    upsert_summary(session_id, summary)
    return {"status": "ok"}


@app.post("/chat", response_model=ChatAnswer)
def chat(payload: ChatRequest) -> ChatAnswer:
    session_id = payload.session_id
    if session_id is None:
        session_id = create_session(payload.question[:30])
    if not get_session(session_id):
        raise HTTPException(status_code=404, detail="session not found")
    add_message(session_id, "user", payload.question)

    summary_row = get_summary(session_id)
    summary_text = summary_row["summary"] if summary_row else None
    history = list_messages(session_id)[-6:]
    prompt = build_prompt(payload.question, history, summary_text)
    try:
        answer = call_llm(prompt)
        add_message(session_id, "assistant", answer)
        sql = sanitize_sql(generate_sql(payload.question))
        rows = execute_sql(sql)
        chart_spec = generate_chart_spec(rows)
        return ChatAnswer(session_id=session_id, answer=answer, chart_spec=chart_spec, rows=rows)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/chat/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    def event_stream() -> Generator[str, None, None]:
        session_id = payload.session_id or create_session(payload.question[:30])
        if not get_session(session_id):
            yield serialize_sse("error", {"message": "session not found"})
            return
        add_message(session_id, "user", payload.question)
        summary_row = get_summary(session_id)
        summary_text = summary_row["summary"] if summary_row else None
        history = list_messages(session_id)[-6:]
        prompt = build_prompt(payload.question, history, summary_text)
        try:
            answer = call_llm(prompt)
            add_message(session_id, "assistant", answer)
            yield serialize_sse("answer", {"session_id": session_id, "content": answer})
            sql = sanitize_sql(generate_sql(payload.question))
            rows = execute_sql(sql)
            chart_spec = generate_chart_spec(rows)
            yield serialize_sse("chart", {"chart_spec": chart_spec, "rows": rows})
        except Exception as exc:
            yield serialize_sse("error", {"message": str(exc)})

    return StreamingResponse(event_stream(), media_type="text/event-stream")
