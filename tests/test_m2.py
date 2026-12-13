import asyncio
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
import main
import rag


def test_evidence_is_owned_by_server():
    chunks = [dict(source="Reader.pdf",page=8,text="A policy records risk tolerance.")]
    def result(chunk,quote,statement):
        return rag.parse_claims(json.dumps({"claims":[dict(chunk=chunk,quote=quote,statement=statement)]}),chunks)
    assert not result(2,"risk tolerance","Answer").found
    assert not result(1,"invented quote","Answer").found
    assert not result(1,"risk tolerance","Answer [p.999]").found
    assert result(1,"risk tolerance","It records risk tolerance.").citations[0].page == 8


def test_gate_makes_no_answer_call():
    async def check():
        with patch.object(rag,"generate",side_effect=AssertionError("unexpected model call")):
            answer,_,_=await rag.run_query(rag.Question(question="How hot should I bake sourdough bread?"),None)
            assert answer.model_dump()=={"answer":rag.UNKNOWN,"found":False,"citations":[]}
    asyncio.run(check())


def test_contract_and_m1_calendar():
    with TestClient(main.app) as c:
        bad=c.post("/extract",json={"text":"Rahul paid 500 rupees on 30 February 2026."})
        assert bad.status_code==422
        assert "calendar date" in bad.json()["detail"]
        assert c.post("/answer",json={"question":"x","history":[{"role":"system","content":"x"}]}).status_code==422
        schema=c.get("/openapi.json").json()["paths"]
        assert all(path in schema for path in ["/answer","/chat","/extract"])


def test_payment_list_and_unknown_person():
    async def stream(provider,prompt,client):
        yield '{"payments":[{"name":"Someone","amount":null,"date":null},{"name":"Arun","amount":300,"date":"yesterday"}]}'
    with TestClient(main.app) as c, patch.object(main,"stream_model",stream):
        rows=c.post("/extract",json={"text":"Someone paid. Arun paid 300 yesterday."}).json()["payments"]
        assert rows[0]["name"] is None and rows[1]["name"]=="Arun"
