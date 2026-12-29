"""大模型调用封装（OpenAI 兼容接口：火山方舟豆包 / DeepSeek）"""
import json
import re

from openai import OpenAI

from . import config


def _client():
    if not config.LLM_API_KEY:
        raise RuntimeError("未配置 LLM_API_KEY：请在 .env 中填写豆包/DeepSeek 的 API Key 后重启服务")
    return OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)


def chat_text(system, user, temperature=0.0):
    resp = _client().chat.completions.create(
        model=config.LLM_MODEL,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return (resp.choices[0].message.content or "").strip()


def chat_json(system, user):
    """要求模型输出 JSON，做一次代码围栏/花括号兜底解析"""
    text = chat_text(system, user)
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group(0))
        raise RuntimeError(f"模型输出不是合法 JSON：{text[:200]}")
