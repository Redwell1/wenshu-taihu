FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 应用代码、评测报告数据（/api/eval 读取 eval/*.csv）、初始化脚本
COPY app ./app
COPY eval ./eval
COPY sql ./sql

EXPOSE 8000

# 云平台通过 PORT 环境变量注入端口；本地默认为 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
