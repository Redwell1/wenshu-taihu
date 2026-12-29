"""全局配置：从 .env 读取连接串、模型与安全参数"""
import os

from dotenv import load_dotenv

load_dotenv()

ADMIN_DSN = os.getenv("ADMIN_DSN", "postgresql://postgres@127.0.0.1:5432/wenshu_taihu")
READONLY_DSN = os.getenv(
    "READONLY_DSN", "postgresql://qa_readonly:qa_readonly_demo@127.0.0.1:5432/wenshu_taihu"
)

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
LLM_MODEL = os.getenv("LLM_MODEL", "doubao-seed-1-6-250615")

MAX_LIMIT = int(os.getenv("MAX_LIMIT", "1000"))
STATEMENT_TIMEOUT_MS = int(os.getenv("STATEMENT_TIMEOUT_MS", "5000"))
MAX_REPAIR = int(os.getenv("MAX_REPAIR", "2"))
