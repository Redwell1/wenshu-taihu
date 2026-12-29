"""数据库访问层：口径/事件读取、只读执行、审计与评测落库"""
from datetime import date, datetime
from decimal import Decimal

import psycopg2
import psycopg2.extras

from . import config

# 提供给 SQL Agent 的表结构摘要（保持与 init_db.sql 一致）
SCHEMA_TEXT = """
可用视图/表（只读）：
1) v_water_yearly(year INT 年份, region TEXT 区域, total_phosphorus NUMERIC 总磷mg/L,
   total_nitrogen NUMERIC 总氮mg/L, algae_density NUMERIC 藻密度万个/L,
   transparency NUMERIC 透明度m, water_class TEXT 水质类别, source TEXT 数据来源)
2) dim_metric(metric_code, metric_name, unit, definition, calc_rule, source_org, keywords) 口径词典
3) fact_events(id, year, event_name, description, source) 治理事件
数据范围：2007-2024 年，区域均为“太湖”；2018 年 transparency 为空值（NULL）。
"""


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _connect(dsn):
    return psycopg2.connect(dsn)


def fetch_metrics():
    """读取全部口径词典"""
    with _connect(config.READONLY_DSN) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM dim_metric ORDER BY metric_code")
            return [dict(r) for r in cur.fetchall()]


def match_metrics(question, top_k=4):
    """按关键词给口径词典打分，返回最相关的若干条"""
    try:
        metrics = fetch_metrics()
    except Exception:
        return []
    scored = []
    for m in metrics:
        kws = [k.strip() for k in (m.get("keywords") or "").split(",") if k.strip()]
        score = sum(1 for k in kws if k and k in question)
        if m.get("metric_name") and m["metric_name"] in question:
            score += 2
        if score:
            scored.append((score, m))
    scored.sort(key=lambda x: -x[0])
    return [m for _, m in scored[:top_k]]


def run_select(sql):
    """用只读角色执行 SELECT，返回 (列名列表, 行列表)"""
    with _connect(config.READONLY_DSN) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SET statement_timeout = %s", (config.STATEMENT_TIMEOUT_MS,))
            cur.execute(sql)
            cols = [d.name for d in cur.description]
            rows = [{k: _jsonable(v) for k, v in dict(r).items()} for r in cur.fetchall()]
    return cols, rows


def write_audit(question, intent, sql_text, status, repaired, row_count, latency_ms):
    try:
        with _connect(config.ADMIN_DSN) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO audit_log
                       (question, intent, sql_text, status, repaired, row_count, latency_ms)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (question, intent, sql_text, status, repaired, row_count, latency_ms),
                )
    except Exception as exc:  # 审计失败不影响主流程
        print("[audit] write failed:", exc)


def fetch_audit(limit=50):
    try:
        with _connect(config.ADMIN_DSN) as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SELECT * FROM audit_log ORDER BY id DESC LIMIT %s", (limit,)
                )
                return [{k: _jsonable(v) for k, v in dict(r).items()} for r in cur.fetchall()]
    except Exception:
        return []
