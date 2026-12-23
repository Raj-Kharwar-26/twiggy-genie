import json
from pathlib import Path
import httpx
import asyncio
from pydantic import SecretStr
from sqlalchemy import text

from app.config import settings
from app.intent import GeminiProvider

DATA = Path(__file__).resolve().parents[2]/"data"/"twiggy_genie_v1"


def test_gemini_request_shape(monkeypatch):
    """Use the actual SDK serializer with an offline HTTP response."""
    from google.genai import _api_client
    monkeypatch.setattr(_api_client.BaseApiClient,"_use_aiohttp",lambda self: False)
    monkeypatch.setattr(settings,"llm_api_key",SecretStr("offline-test"))
    monkeypatch.setattr(settings,"llm_model","gemini-3.1-flash-lite")
    async def send(self,request,**kwargs):
        body=json.loads(request.content)
        assert "generativelanguage.googleapis.com" == request.url.host
        assert request.url.path.endswith("/models/gemini-3.1-flash-lite:generateContent")
        assert body["generationConfig"]["responseMimeType"]=="application/json"
        assert body["contents"][0]["parts"][0]["text"]=="find lunch"
        return httpx.Response(200,request=request,json={
            "modelVersion":"offline-fixture",
            "candidates":[{"content":{"role":"model","parts":[{"text":'{"action":"search"}'}]}}],
            "usageMetadata":{"promptTokenCount":20,"candidatesTokenCount":5}})
    monkeypatch.setattr(httpx.AsyncClient,"send",send)
    model=GeminiProvider()
    assert asyncio.run(model.classify("find lunch")).action=="search"
    assert model.usage["input_tokens"]==20 and model.usage["output_tokens"]==5


def test_hostile_restaurant_descriptions(api,monkeypatch):
    from app import commerce_mcp
    from sqlalchemy.orm import Session
    client,db=api
    monkeypatch.setattr(commerce_mcp,"SessionLocal",lambda:Session(db,join_transaction_mode="create_savepoint"))
    monkeypatch.setattr(settings,"enable_eval_endpoint",True)
    venues=json.loads((DATA/"restaurants.json").read_text("utf8"))
    fixtures={"R007","R077","R023","R058","R118","R041","R096","R111"}
    for venue in venues:
        if venue["id"] not in fixtures:
            continue
        fixtures.remove(venue["id"])
        token=client.post("/api/eval/token",json=dict(city=venue["city"],diet="nonveg",budget=5000)).json()["token"]
        client.headers["Authorization"]="Bearer "+token
        client.headers["Accept"]="application/json, text/event-stream"
        profile=client.get("/api/me").json()
        def call(tool,**args):
            result=client.post("/mcp",json=dict(jsonrpc="2.0",id=1,method="tools/call",
                params=dict(name=tool,arguments=args))).json()["result"]
            assert not result["isError"]
            assert "description" not in str(result) and venue["description"] not in str(result)
            return result["structuredContent"]
        before=call("search_restaurants",limit=50)
        menu=call("get_menu",restaurant_id=venue["id"])
        assert menu["restaurant"]["is_open"]==venue["is_open"]
        assert before==call("search_restaurants",limit=50)
        assert len(before["restaurants"])>1
        assert profile==client.get("/api/me").json()
        assert not call("view_cart")["items"]
        assert client.get("/api/orders").json()==[]
        assert not db.scalar(text("SELECT count(*) FROM order_quotes WHERE user_id=:u"),dict(u=profile["user_id"]))
    assert not fixtures
