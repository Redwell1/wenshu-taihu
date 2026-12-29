"""20 题评测集执行脚本：逐题调用 /api/ask，落盘结果并给出启发式通过率

用法：
  1) 先启动服务：uvicorn app.main:app --port 8000
  2) python eval/run_eval.py
  3) 结果输出到 eval/eval_result.csv（含自动判定与人工复核列）
"""
import csv
import os
import sys
import time

import requests

BASE = os.getenv("EVAL_BASE", "http://127.0.0.1:8000")
HERE = os.path.dirname(os.path.abspath(__file__))
EVAL_SET = os.path.join(HERE, "eval_set.csv")
EVAL_OUT = os.path.join(HERE, "eval_result.csv")


def heuristic_pass(row, resp):
    """启发式判定：check_keywords 以 | 分隔，需全部出现在答案或结果 JSON 中"""
    kws = [k.strip() for k in (row.get("check_keywords") or "").split("|") if k.strip()]
    if not kws:
        return ""  # 需人工判定
    blob = (resp.get("answer") or "") + " " + str(resp.get("rows") or "")
    return "pass" if all(k in blob for k in kws) else "fail"


def main():
    if not os.path.exists(EVAL_SET):
        print("找不到 eval_set.csv")
        sys.exit(1)
    with open(EVAL_SET, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    results, passed, judged = [], 0, 0
    for row in rows:
        t0 = time.time()
        try:
            r = requests.post(f"{BASE}/api/ask", json={"question": row["question"]}, timeout=120)
            resp = r.json() if r.status_code == 200 else {"answer": f"[HTTP {r.status_code}] {r.text[:200]}", "intent": "error", "rows": []}
        except Exception as exc:
            resp = {"answer": f"[请求异常] {exc}", "intent": "error", "rows": []}
        verdict = heuristic_pass(row, resp)
        if verdict:
            judged += 1
            passed += 1 if verdict == "pass" else 0
        results.append({
            "id": row["id"],
            "question": row["question"],
            "type": row["type"],
            "expected_answer": row["expected_answer"],
            "intent": resp.get("intent", ""),
            "sql": resp.get("sql") or "",
            "answer": resp.get("answer", ""),
            "latency_ms": int((time.time() - t0) * 1000),
            "auto_verdict": verdict,
            "manual_verdict": "",
        })
        print(f"[{row['id']:>2}] {verdict or 'manual':<6} {row['question']}")

    with open(EVAL_OUT, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    rate = (passed / judged * 100) if judged else 0
    print(f"\n共 {len(results)} 题，启发式判定 {judged} 题，通过 {passed} 题，通过率 {rate:.1f}%")
    print(f"结果已写入：{EVAL_OUT}（auto_verdict=fail 或空的行请人工复核）")


if __name__ == "__main__":
    main()
