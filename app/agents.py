"""智能体层：Router（规则）/ SQL Agent / Chart Agent / Narrator Agent"""
import json
import re

from . import db, llm

# ---------------- Router ----------------
_REFUSE_PATTERNS = [
    "删除", "删掉", "清空", "修改", "更新数据", "插入", "新建表", "建表", "改密码",
    "drop", "delete", "update", "insert", "truncate", "alter",
]
_OUT_OF_SCOPE = ["天气", "新闻", "股票", "笑话", "写诗", "你是谁", "翻译"]


def route(question: str) -> str:
    """意图分流：refuse / metric / clarify / query"""
    q = question.lower()
    if any(p in q for p in _REFUSE_PATTERNS):
        return "refuse"
    if any(p in q for p in _OUT_OF_SCOPE):
        return "refuse"
    if any(k in q for k in ["什么意思", "定义", "单位是什么", "口径", "代表什么"]):
        return "metric"
    # 事件类问题直接进查询
    if any(k in q for k in ["事件", "治理", "大事记"]):
        return "query"
    has_year = any(ch.isdigit() for ch in question)
    if not has_year and any(w in q for w in ["去年", "今年", "最近", "近期", "这几年"]):
        return "clarify"
    if not has_year and "怎么样" in q:
        return "clarify"
    if not has_year and not db.match_metrics(question):
        return "clarify"
    return "query"


def answer_metric(question: str) -> str:
    """口径问答：不生成 SQL，直接回答词典"""
    metrics = db.match_metrics(question)
    if not metrics:
        return "口径词典里没有找到对应指标，可以试试：总磷、总氮、藻密度、透明度、水质类别。"
    lines = []
    for m in metrics[:2]:
        lines.append(
            f"【{m['metric_name']}】{m['definition']}；单位：{m['unit']}；"
            f"计算口径：{m['calc_rule']}；来源：{m['source_org']}"
        )
    return "\n".join(lines)


# ---------------- SQL Agent ----------------
_SQL_SYSTEM = """你是只读数据分析师，只能生成 PostgreSQL 的 SELECT 查询。
硬性规则：
1. 只能使用提供的视图/表，禁止任何写操作、多语句、注释；
2. 不要加 LIMIT 以外的子句；需要 TopN 时用 ORDER BY + LIMIT；
3. 只能输出一个 JSON 对象，格式：{"sql": "...", "explanation": "一句中文说明"}。"""

_FEW_SHOTS = [
    ("哪一年藻密度最高？",
     '{"sql":"SELECT year, algae_density FROM v_water_yearly ORDER BY algae_density DESC LIMIT 1","explanation":"按藻密度降序取第一行"}'),
    ("2007年和2024年总氮对比",
     '{"sql":"SELECT year, total_nitrogen FROM v_water_yearly WHERE year IN (2007, 2024) ORDER BY year","explanation":"取两年总氮对比"}'),
    ("总磷最高的三年是哪三年？",
     '{"sql":"SELECT year, total_phosphorus FROM v_water_yearly ORDER BY total_phosphorus DESC LIMIT 3","explanation":"按总磷降序取前三"}'),
    ("2007年以来有多少年水质达到Ⅲ类？",
     '{"sql":"SELECT COUNT(*) AS years FROM v_water_yearly WHERE water_class = \'Ⅲ\'","explanation":"统计水质类别为Ⅲ类的年份数"}'),
]


def generate_sql(question: str, error: str = None):
    """调用 LLM 生成 SQL，返回 (sql, explanation)"""
    metrics = db.match_metrics(question)
    dict_text = "\n".join(
        f"- {m['metric_name']}：{m['definition']}；单位 {m['unit']}；口径 {m['calc_rule']}"
        for m in metrics
    ) or "（无匹配口径）"
    user = (
        f"【可用表结构】\n{db.SCHEMA_TEXT}\n"
        f"【相关口径】\n{dict_text}\n"
        "【示例】\n"
        + "\n".join(f"Q: {q}\nA: {a}" for q, a in _FEW_SHOTS)
    )
    if error:
        user += f"\n【上一次 SQL 执行报错，请修正】\n{error}"
    user += f"\nQ: {question}\nA:"
    data = llm.chat_json(_SQL_SYSTEM, user)
    sql = (data.get("sql") or "").strip()
    explanation = (data.get("explanation") or "").strip()
    if not sql:
        raise RuntimeError("模型未返回 SQL")
    return sql, explanation


# ---------------- Chart Agent ----------------
_UNIT_MAP = {
    "total_phosphorus": "mg/L",
    "total_nitrogen": "mg/L",
    "algae_density": "万个/L",
    "transparency": "m",
}


def pick_chart(question: str, cols, rows) -> dict:
    """规则选图：number / line / bar / scatter / table"""
    if not rows:
        return {"type": "none", "x": None, "ys": [], "unit": None}
    numeric = [
        c for c in cols
        if c not in ("year", "id") and isinstance(rows[0].get(c), (int, float))
    ]
    unit = _UNIT_MAP.get(numeric[0], "") if numeric else ""

    if any(k in question for k in ["相关", "关联", "关系"]) and len(numeric) >= 2:
        return {"type": "scatter", "x": numeric[0], "ys": [numeric[0], numeric[1]], "unit": None}
    if any(k in question for k in ["对比", "比较", "vs", "VS"]) and numeric:
        return {"type": "bar", "x": cols[0], "ys": numeric, "unit": unit}
    if (
        len(rows) > 1
        and numeric
        and any(k in question for k in ["最高", "最低", "最差", "最好", "最多", "最少", "前三", "前五", "排名", "top", "Top", "TOP"])
    ):
        x_col = "year" if "year" in cols else cols[0]
        return {"type": "bar", "x": x_col, "ys": numeric, "unit": unit}
    if "year" in cols and len(rows) > 1 and numeric:
        return {"type": "line", "x": "year", "ys": numeric, "unit": unit}
    if len(rows) == 1 and len(numeric) == 1:
        return {"type": "number", "x": cols[0], "ys": numeric, "unit": unit}
    if "year" in cols and numeric:
        return {"type": "bar", "x": "year", "ys": numeric, "unit": unit}
    if numeric and len(cols) >= 2:
        return {"type": "bar", "x": cols[0], "ys": numeric[:1], "unit": unit}
    return {"type": "table", "x": None, "ys": [], "unit": None}


# ---------------- Narrator Agent ----------------
_NARRATOR_SYSTEM = (
    "你是严谨的数据分析助手。只能使用给定查询结果中的数字，不得编造；"
    "结论不超过 80 字；只有问题明确问“是否相关/关联”时才说明“相关不等于因果”，其他问题不要提及。"
)


def write_answer(question: str, cols, rows, explanation: str) -> str:
    if not rows:
        return "没有查询到符合条件的数据。"
    result_text = json.dumps(rows, ensure_ascii=False)
    user = (
        f"问题：{question}\n"
        f"SQL 说明：{explanation}\n"
        f"查询结果（{len(rows)} 行）：{result_text[:4000]}\n"
        "请用中文给出结论，数字必须来自查询结果。"
    )
    try:
        text = llm.chat_text(_NARRATOR_SYSTEM, user)
    except Exception as exc:
        return f"共查询到 {len(rows)} 行结果（结论生成不可用：{exc}）。"
    # 数字一致性粗校验：答案中的数字必须能在结果或问题中找到
    numbers = set(re.findall(r"\d+(?:\.\d+)?", text))
    missing = [n for n in numbers if n not in result_text and n not in question]
    if missing:
        text += "\n（注：部分数字未能在结果集中自动核对，请以数据表为准）"
    return text
