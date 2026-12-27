import json
import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .config import settings
from . import db
from .providers import stream_provider

app = FastAPI(title="DRIFT AI API", version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Development-only in-memory limiter. Replace with shared Redis-backed limits before public deployment.
hits = defaultdict(deque)

@app.on_event("startup")
def startup():
    db.init_db()

class ChatInput(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=12_000)

def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "drift-ai-api",
        "version": "0.3.0",
        "mode": "demo" if settings.demo_mode else "provider"
    }

@app.get("/v1/conversations")
def conversations():
    return {"items": db.list_conversations()}

@app.get("/v1/conversations/{conversation_id}")
def conversation(conversation_id: str):
    item = db.get_conversation(conversation_id)
    if not item:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return item

@app.post("/v1/chat/stream")
async def chat_stream(payload: ChatInput, request: Request):
    now = time.time()
    client_ip = request.client.host if request.client else "unknown"
    bucket = hits[client_ip]
    while bucket and now - bucket[0] > 60:
        bucket.popleft()
    if len(bucket) >= settings.max_messages_per_minute:
        raise HTTPException(status_code=429, detail="Local development rate limit reached. Please wait a minute.")
    bucket.append(now)

    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Message cannot be blank")
    if len(message) > settings.max_message_chars:
        raise HTTPException(status_code=413, detail="Message is too long")

    conversation_id = payload.conversation_id or str(uuid.uuid4())
    existing = db.get_conversation(conversation_id)
    if payload.conversation_id and not existing:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not existing:
        db.create_conversation(conversation_id, message)

    # Build model context from persisted conversation, then append current user turn.
    prior = db.get_conversation(conversation_id)["messages"]
    model_messages = [{"role": m["role"], "content": m["content"]} for m in prior[-30:]]
    model_messages.append({"role": "user", "content": message})
    db.add_message(conversation_id, "user", message)

    async def events():
        answer_parts = []
        yield sse("meta", {"conversation_id": conversation_id})
        try:
            async for token in stream_provider(model_messages):
                answer_parts.append(token)
                yield sse("token", {"text": token})
            answer = "".join(answer_parts).strip()
            if answer:
                db.add_message(conversation_id, "assistant", answer)
            yield sse("done", {"conversation_id": conversation_id})
        except Exception as exc:
            # Avoid returning provider response bodies, credentials or stack traces to clients.
            message = str(exc)
            if "Provider is not configured" in message or "HTTP " in message:
                safe = message
            else:
                safe = "The AI service could not complete this request. Check the backend logs."
            yield sse("error", {"message": safe})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
