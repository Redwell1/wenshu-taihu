"""《问数·太湖》FastAPI 入口：只读数据问答智能体"""
import csv
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import agents, config, db, guard
from .schemas import AskRequest, AskResponse, Evidence

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
EVAL_DIR = BASE_DIR.parent / "eval"

app = FastAPI(title="问数·太湖", version="0.1.0", description="太湖水质数据只读问答智能体")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_FEEDBACK = []  # 内存反馈记录（骨架演示用）


@app.get("/")
def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/audit")
def audit_page():
    return FileResponse(str(STATIC_DIR / "audit.html"))


@app.get("/eval")
def eval_page():
    return FileResponse(str(STATIC_DIR / "eval.html"))


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_configured": bool(config.LLM_API_KEY)}


@app.get("/api/dictionary")
def dictionary():
    try:
        return db.fetch_metrics()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"读取口径词典失败：{exc}")


@app.get("/api/audit")
def audit(limit: int = 50):
    return db.fetch_audit(limit)


@app.post("/api/feedback")
def feedback(payload: dict):
    _FEEDBACK.append(payload)
    return {"ok": True}


def _read_csv(path):
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@app.get("/api/eval")
def eval_report():
    """读取评测集与评测结果，合并选图/难度等字段并给出汇总指标"""
    eval_set = {r["id"]: r for r in _read_csv(EVAL_DIR / "eval_set.csv")}
    results = _read_csv(EVAL_DIR / "eval_result.csv")

    rows, latencies = [], []
    auto_judged = auto_passed = manual_passed = 0
    for r in results:
        s = eval_set.get(r["id"], {})
        verdict = r.get("auto_verdict") or r.get("manual_verdict") or ""
        passed = verdict == "pass" or r.get("manual_verdict") == "pass"
        if r.get("auto_verdict"):
            auto_judged += 1
            auto_passed += 1 if r["auto_verdict"] == "pass" else 0
        if r.get("manual_verdict") == "pass":
            manual_passed += 1
        try:
            lat = int(r.get("latency_ms") or 0)
        except ValueError:
            lat = 0
        latencies.append(lat)
        rows.append({
            "id": int(r["id"]),
            "question": r["question"],
            "type": r["type"],
            "difficulty": s.get("difficulty", ""),
            "expected_answer": r["expected_answer"],
            "expected_chart": s.get("chart", ""),
            "intent": r.get("intent", ""),
            "sql": r.get("sql", ""),
            "answer": r.get("answer", ""),
            "latency_ms": lat,
            "auto_verdict": r.get("auto_verdict", ""),
            "manual_verdict": r.get("manual_verdict", ""),
            "passed": passed,
        })

    total = len(rows)
    return {
        "summary": {
            "total": total,
            "auto_judged": auto_judged,
            "auto_passed": auto_passed,
            "auto_pass_rate": round(auto_passed / auto_judged * 100, 1) if auto_judged else 0,
            "manual_passed": manual_passed,
            "passed": sum(1 for r in rows if r["passed"]),
            "avg_latency_ms": int(sum(latencies) / total) if total else 0,
        },
        "rows": rows,
    }


def _finish(question, intent, sql, explanation, chart, cols, rows, answer, t0, status="ok", repaired=False):
    latency_ms = int((time.time() - t0) * 1000)
    db.write_audit(question, intent, sql, status, repaired, len(rows), latency_ms)
    return AskResponse(
        intent=intent,
        answer=answer,
        sql=sql,
        explanation=explanation,
        chart=chart,
        columns=cols,
        rows=rows,
        evidence=Evidence(
            latency_ms=latency_ms, repaired=repaired, row_count=len(rows), status=status
        ),
    )


@app.post("/api/ask", response_model=AskResponse)
def ask(req: AskRequest):
    t0 = time.time()
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="问题不能为空")

    intent = agents.route(question)

    if intent == "refuse":
        return _finish(
            question, "refuse", None, None, None, [], [],
            "我只做太湖数据的只读查询，不能修改数据，也不回答与太湖数据无关的问题。"
            "你可以问：2007–2024 年总磷怎么变化？",
            t0,
        )
    if intent == "metric":
        return _finish(question, "metric", None, None, None, [], [], agents.answer_metric(question), t0)
    if intent == "clarify":
        return _finish(
            question, "clarify", None, None, None, [], [],
            "想查哪个指标、哪一年？目前数据覆盖 2007–2024 年、区域为太湖。"
            "例如可以问：“2015–2024 年总磷怎么变化？”",
            t0,
        )

    # ---- 问数链路：生成 SQL → 校验 → 执行 → 报错自修复 ----
    try:
        sql, explanation = agents.generate_sql(question)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:  # 模型名错误、Key 无效、网络失败等
        raise HTTPException(status_code=502, detail=f"模型调用失败：{str(exc)[:300]}")

    repaired = False
    error = None
    cols, rows, executed = [], [], False

    for attempt in range(config.MAX_REPAIR + 1):
        ok, result = guard.validate_sql(sql)
        if not ok:
            error = f"SQL 校验未通过：{result}"
        else:
            try:
                cols, rows = db.run_select(result)
                sql = result
                executed = True
                break
            except Exception as exc:
                error = str(exc).strip()
        if attempt < config.MAX_REPAIR:
            try:
                sql, explanation = agents.generate_sql(question, error=error)
                repaired = True
            except Exception:
                break

    if not executed:
        return _finish(
            question, "query", sql, explanation, None, [], [],
            f"查询未能执行成功：{error}", t0, status="error", repaired=repaired,
        )

    chart = agents.pick_chart(question, cols, rows)
    answer = agents.write_answer(question, cols, rows, explanation)
    return _finish(question, "query", sql, explanation, chart, cols, rows, answer, t0, repaired=repaired)
