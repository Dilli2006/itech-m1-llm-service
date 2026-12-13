"""Run the same grounded answer service used by FastAPI; CI runs a stratified ten."""
import argparse
import asyncio
import json
from pathlib import Path
import re
import statistics
from time import perf_counter
import numpy as np
from fastapi import HTTPException

from providers import make_client, usage_log
from rag import Question, UNKNOWN, run_query
from retrieval import search

CI_IDS = [1,3,6,9,13,15,19,24,25,28]


def evaluate_answer(case, answer):
    if not case["page"]:
        return not answer.found and answer.answer==UNKNOWN and not answer.citations
    text=re.sub(r"\[p\.\d+\]","",answer.answer.lower())
    return answer.found and all(re.search(part,text) for part in case["match"].split(";"))


async def run(args):
    gold=json.loads(Path("golden.json").read_text())
    if args.n==10:
        gold=[r for r in gold if r["id"] in CI_IDS]
    else:
        gold=gold[:args.n]
    variants=["improved"] if args.n<30 else ["baseline","hybrid","reranked","gated","improved"]
    results=[]
    if args.resume and args.n==30 and Path("evidence/eval-results.json").exists():
        results=json.loads(Path("evidence/eval-results.json").read_text(encoding="utf8"))
    search()
    async with make_client() as client:
        for variant in variants:
            for case in gold:
                if any(r["id"]==case["id"] and r["variant"]==variant for r in results):
                    continue
                meter=[]
                token=usage_log.set(meter)
                start=perf_counter()
                try:
                    req=Question(question=case["question"],history=case.get("history",[]))
                    error=None
                    try:
                        answer,ranked,query=await run_query(req,client,variant)
                    except HTTPException:
                        await asyncio.sleep(32)
                        try:
                            answer,ranked,query=await run_query(req,client,variant)
                        except HTTPException as exc:
                            from rag import Answer
                            answer=Answer(answer="",found=False,citations=[])
                            ranked,query,error=[],req.question,exc.status_code
                finally:
                    usage_log.reset(token)
                elapsed=perf_counter()-start
                pages=[c["page"] for c,_ in ranked]
                cited=[c.page for c in answer.citations]
                correct=bool(evaluate_answer(case,answer))
                item=dict(id=case["id"],variant=variant,type=case["type"],page=case["page"],query=query,
                          pages=pages,cited=cited,correct=correct,found=answer.found,answer=answer.answer,
                          seconds=round(elapsed,3),usage=meter,error=error)
                results.append(item)
                if args.n==30:
                    Path("evidence/eval-results.json").write_text(json.dumps(results,indent=2),encoding="utf8")
                print(variant,case["id"],"correct" if correct else "miss",flush=True)
                await asyncio.sleep(.45)
            if args.n==30:
                Path("evidence/eval-results.json").write_text(json.dumps(results,indent=2),encoding="utf8")
    if args.n==30:
        write_report(results,variants)
    chosen=[r for r in results if r["variant"]=="improved"]
    score=sum(r["correct"] and (not r["page"] or r["page"] in r["cited"]) for r in chosen)/len(chosen)
    print(f"Grounded score: {score:.2%}; required: {args.min_score:.0%}")
    return int(score<args.min_score)


def summarize(rows):
    n=len(rows)
    usages=[u for r in rows for u in r["usage"]]
    unknown=sum(u["input"] is None for u in usages)
    tin=sum(u["input"] or 0 for u in usages)
    tout=sum(u["output"] or 0 for u in usages)
    return [sum(r["page"] in r["pages"] for r in rows),sum(r["page"] in r["cited"] for r in rows),
            sum(r["correct"] for r in rows),sum(not r["page"] and r["correct"] for r in rows),
            sum(bool(r["page"]) and not r["found"] and not r.get("error") for r in rows),
            round(statistics.median(r["seconds"] for r in rows),2),round(float(np.percentile([r["seconds"] for r in rows],95)),2),
            round(tin/n,1),round(tout/n,1),round((tin*.30+tout*2.50)/1e6/n,6),unknown]


def write_report(rows,variants):
    columns=[summarize([r for r in rows if r["variant"]==v]) for v in variants]
    lines=["# M2 evaluation","", "All five variants use the same 30 public-document questions and the same deterministic answer matcher. Each call runs with the answer cache disabled. The timings include local retrieval, hosted model calls and any rewrite. CI scores an answerable case only when both the answer and cited page match.","",
           "| Metric | "+" | ".join(variants)+" |","|---|"+"---:|"*len(variants)]
    labels=["Right page in top 5 / 24","Expected page cited / 24","Correct answer / 30","Correct abstention / 6","Wrong abstention / 24","Median seconds","p95 seconds","Reported input tokens / question","Reported output tokens / question","Paid equivalent USD / question","Calls missing token usage"]
    for i,label in enumerate(labels):
        lines.append("| "+label+" | "+" | ".join(str(c[i]) for c in columns)+" |")
    lines+=["","The baseline uses vector search. Each subsequent column adds one component: BM25 with RRF, TinyBERT reranking, the calibrated gate, then follow-up rewriting. All variants validate evidence quotes and build page references server-side. A shortfall on an answerable case can reflect abstention, missing facts, or a mismatch with the declared keyword pattern.","",
            "The gate was fitted on the ten IDs recorded in corpus/index/gate.json. The full-set scores include those development questions. Three questions use history. Match patterns are disclosed in golden.json; no model judge is used.","",
            "The paid equivalent prices all reported usage at the standard Gemini 3.5 Flash-Lite reference tariff of $0.30 input and $2.50 output per million tokens. It is a comparison estimate, not a bill. Missing usage is excluded and counted above. [Google pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite).","",
            "Per-question outputs, providers, page IDs and token counts are in [eval-results.json](evidence/eval-results.json)."]
    notes=Path("evidence/evaluation-notes.md")
    if notes.exists(): lines+=["",notes.read_text(encoding="utf8")]
    Path("report.md").write_text("\n".join(lines)+"\n",encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--n",type=int,choices=range(1,31),default=30)
    parser.add_argument("--min-score",type=float,default=0)
    parser.add_argument("--resume",action="store_true",help="Resume an interrupted full run with unchanged code and corpus")
    raise SystemExit(asyncio.run(run(parser.parse_args())))
