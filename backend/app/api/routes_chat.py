"""SSE chat turns with durable deduplication and authenticated in-process MCP HTTP."""
import asyncio
from hashlib import sha256
import json
import logging
from time import monotonic
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text

from app.api.routes_auth import current_principal
from app.db import engine
from app.genie import Turn, ToolFailure, agent, gates, YES

router = APIRouter(tags=["genie"])
tasks = set()
logger = logging.getLogger(__name__)


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    conversation_id: UUID | None = None
    message_id: UUID
    text: str = Field(min_length=1, max_length=2000)


def reserve(uid, msg):
    params = dict(uid=uid, cid=msg.conversation_id or uuid4(), mid=msg.message_id,
                  digest=sha256(msg.text.encode()).hexdigest())
    with engine.begin() as db:
        db.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"), params)
        prior = db.execute(text("""SELECT conversation_id, digest, events FROM chat_messages
            WHERE user_id=:uid AND message_id=:mid"""), params).first()
        if prior:
            if prior.digest != params["digest"] or (msg.conversation_id and msg.conversation_id != prior.conversation_id):
                raise HTTPException(409, "Message identifier already used")
            if prior.events is None:
                raise HTTPException(409, "Message already received. Refresh the cart before continuing.")
            return prior.events, None, None, None
        if not msg.conversation_id:
            db.execute(text("INSERT INTO conversations(id,user_id) VALUES (:cid,:uid)"), params)
        state = db.scalar(text("SELECT state FROM conversations WHERE user_id=:uid AND id=:cid"), params)
        if state is None:
            raise HTTPException(404, "Conversation not found")
        if db.scalar(text("""SELECT 1 FROM chat_messages WHERE user_id=:uid AND conversation_id=:cid
            AND events IS NULL AND created_at>now()-interval '60 seconds'"""), params):
            raise HTTPException(409, "Wait for the previous reply")
        db.execute(text("""INSERT INTO chat_messages(user_id,conversation_id,message_id,digest)
            VALUES (:uid,:cid,:mid,:digest)"""), params)
        latest = db.scalar(text("SELECT id FROM orders WHERE user_id=:uid ORDER BY placed_at DESC LIMIT 1"), params)
        state["default_budget"] = db.scalar(text(
            "SELECT default_budget_paise FROM user_profiles WHERE user_id=:uid"), params)
        return None, params, state, str(latest) if latest else None


def save(params, state, events):
    with engine.begin() as db:
        db.execute(text("""UPDATE conversations SET state=CAST(:state AS jsonb),updated_at=now()
            WHERE user_id=:uid AND id=:cid"""), {**params,"state":json.dumps(state)})
        db.execute(text("""UPDATE chat_messages SET events=CAST(:events AS jsonb)
            WHERE user_id=:uid AND message_id=:mid"""), {**params,"events":json.dumps(events)})


async def run_mcp(app, authorization, turn, mid):
    headers = {"Authorization": authorization}
    if turn.pending and turn.pending["kind"]=="stage" and turn.t in YES | {"stage cart"}:
        headers["X-Stage-Over-Budget"] = "true"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), headers=headers,
                                 follow_redirects=False) as http:
        async with streamable_http_client("http://twiggy.local/mcp", http_client=http,
                                          terminate_on_close=False) as (read,write,_):
            async with ClientSession(read,write) as session:
                await session.initialize()

                async def call(name, **args):
                    if name == "place_order":
                        args["idempotency_key"] = str(mid)
                    start = monotonic()
                    turn.emit("tool_start", tool=name)
                    status = "error"
                    try:
                        response = await session.call_tool(name, args)
                        data = response.structuredContent
                        if response.isError:
                            raise ToolFailure(data["error"])
                        status = "ok"
                        return data
                    finally:
                        turn.emit("tool_end", tool=name, status=status,
                                  summary="Completed" if status=="ok" else "Request declined",
                                  duration_ms=round((monotonic()-start)*1000))

                turn.call = call
                try:
                    await agent.ainvoke({"turn":turn})
                except ToolFailure as exc:
                    turn.emit("error", code=exc.error["code"], message=exc.error["message"])
                except ValidationError:
                    turn.say("Please check the quantity, budget or delivery time.")


def encode(event):
    return f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"


@router.post("/api/chat")
async def chat(msg: Message, request: Request, principal=Depends(current_principal)):
    uid = principal[0].id
    replay, params, state, latest = await asyncio.to_thread(reserve, uid, msg)
    headers = {"Cache-Control":"no-store", "X-Accel-Buffering":"no"}
    if replay:
        return StreamingResponse(iter(map(encode,replay)), media_type="text/event-stream", headers=headers)
    queue = asyncio.Queue()
    events = []
    key = (uid, params["cid"], principal[1].id)
    authorization = request.headers["authorization"]
    app = request.app

    def emit(event, **data):
        record = dict(event=event, conversation_id=str(params["cid"]), sequence=len(events)+1, **data)
        events.append(record)
        if event != "done":
            queue.put_nowait(record)

    async def process():
        emit("conversation")
        try:
            turn = Turn(state, msg.text, key, None, emit, latest)
            async with asyncio.timeout(35):
                await run_mcp(app, authorization, turn, msg.message_id)
        except Exception as exc:
            logger.error("Chat failed (%s)", type(exc).__name__)
            gates.pop(key, None)
            emit("error", code="AGENT_UNAVAILABLE", message="Genie is temporarily unavailable. Please refresh your cart.")
        finally:
            emit("done")
            try:
                await asyncio.to_thread(save, params, state, events)
            except Exception:
                gates.pop(key, None)
                queue.put_nowait(dict(event="error",code="CHECKPOINT_FAILED",message="Refresh your cart before continuing.",
                                      conversation_id=str(params["cid"]),sequence=len(events)))
                events[-1]["sequence"] += 1
            finally:
                queue.put_nowait(events[-1])

    async def stream():
        while True:
            record = await queue.get()
            yield encode(record)
            if record["event"] == "done":
                break

    task = asyncio.create_task(process())
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)
