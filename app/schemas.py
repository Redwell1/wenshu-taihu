"""请求/响应模型"""
from typing import Any, Optional

from pydantic import BaseModel


class AskRequest(BaseModel):
    question: str
    session_id: Optional[str] = None


class Evidence(BaseModel):
    latency_ms: int
    repaired: bool = False
    row_count: int = 0
    status: str = "ok"


class AskResponse(BaseModel):
    intent: str
    answer: str
    sql: Optional[str] = None
    explanation: Optional[str] = None
    chart: Optional[dict[str, Any]] = None
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    evidence: Evidence
