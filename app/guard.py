"""SQL 安全护栏：只读校验 + 强制 LIMIT"""
import re

from . import config

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|call|do|"
    r"merge|vacuum|analyze|set|reset|begin|commit|rollback|lock)\b",
    re.I,
)
_SYSTEM_TABLES = re.compile(r"\b(pg_[a-z_]+|information_schema)\b", re.I)


def validate_sql(sql):
    """校验并规整 SQL。返回 (是否通过, 规整后的SQL 或 拒绝原因)"""
    if not sql or not sql.strip():
        return False, "空 SQL"
    s = sql.strip().rstrip(";").strip()
    low = s.lower()

    if ";" in s:
        return False, "禁止多语句"
    if "--" in s or "/*" in s:
        return False, "禁止注释"
    if not (low.startswith("select") or low.startswith("with")):
        return False, "只允许 SELECT / WITH 只读查询"
    if _FORBIDDEN.search(low):
        return False, "包含禁止的写操作关键字"
    if _SYSTEM_TABLES.search(low):
        return False, "禁止访问系统表"

    if " limit " not in low:
        s = f"{s} LIMIT {config.MAX_LIMIT}"
    return True, s
