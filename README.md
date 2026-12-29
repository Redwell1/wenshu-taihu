# 问数·太湖 — 太湖水质数据只读问答智能体

自然语言 → 口径检索 → SQL 生成 → 只读校验 → 执行 → 报错自修复 → 图表 → 结论。
全链路留痕（审计日志）+ 20 题评测集（自动判定 + 人工复核），面向 2026 无锡「火蜜桃」AIGC 大赛 C 赛道。

## 功能一览

- **问数链路**：Router Agent → 口径检索 → SQL Agent → SQL Guard（只读校验）→ Executor（`qa_readonly` 只读角色 + `statement_timeout`）→ 自修复循环 → Chart Agent → Narrator Agent
- **边界处理**：口径问答（指标定义/单位）、澄清追问、拒答（写操作 / 无关问题）
- **选图规则**：相关分析→散点；对比/比较→柱状；TopN/最高最低→柱状；时间序列→折线；单值→数字；其余→表格
- **三个页面**：问答页 `/`、审计日志页 `/audit`、评测报告页 `/eval`（均支持移动端与亮/暗主题切换）
- **评测**：20 题评测集，自动判定 18/18 通过（100%），澄清/拒答 2 题人工判定通过

## 目录结构

```
app/
  main.py          FastAPI 入口与路由（/ /audit /eval /api/*）
  agents.py        Router / SQL / Chart / Narrator 等 Agent 逻辑
  guard.py         SQL 只读校验
  db.py            数据库访问层（口径、只读执行、审计落库）
  config.py        环境变量配置
  static/          前端页面（index.html / audit.html / eval.html）
eval/
  eval_set.csv     20 题评测集
  eval_result.csv  评测结果（/api/eval 读取，随仓库提交）
  run_eval.py      评测执行脚本
sql/
  init_db.sql      本地 PostgreSQL 16 初始化脚本（含只读角色）
  init_neon.sql    Neon 云数据库兼容版初始化脚本
  seed.sql         种子数据（演示数据，可重复执行）
Dockerfile         容器镜像（Render / Zeabur / HF Spaces 通用）
render.yaml        Render Blueprint 部署配置
.env.example       环境变量样例
```

## 本地运行

前置：PostgreSQL 16 已启动，已创建数据库 `wenshu_taihu`。

```powershell
# 1) 初始化数据库（首次）
psql -U postgres -d wenshu_taihu -f sql/init_db.sql
psql -U postgres -d wenshu_taihu -f sql/seed.sql

# 2) 配置环境变量：复制 .env.example 为 .env 并填入 LLM_API_KEY

# 3) 启动服务
uvicorn app.main:app --port 8000
```

打开 http://127.0.0.1:8000 即可提问；健康检查：`GET /api/health`。

## 评测复现

```powershell
# 服务启动后执行，结果写入 eval/eval_result.csv（UTF-8 BOM，Excel 直接打开）
python eval/run_eval.py
```

## 部署（免费方案：Render + Neon）

### 1. 数据库：Neon

1. 注册 [neon.tech](https://neon.tech)，新建项目，记下连接串（形如 `postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`，**必须带 `sslmode=require`**）
2. 打开 Neon 控制台 → SQL Editor，依次执行：
   - `sql/init_neon.sql` 全部内容（兼容版，去掉了本地专用的只读角色段）
   - `sql/seed.sql` 全部内容（灌入种子数据，可重复执行）
3. 如想保留独立只读角色：取消 `sql/init_neon.sql` 末尾注释并执行；执行报错就跳过，`ADMIN_DSN` 与 `READONLY_DSN` 配同一个连接串即可（SQL Guard 只读校验仍然生效）

### 2. 应用：Render

1. 把 `C赛道_问数太湖` 目录推到 GitHub 仓库（**确认 `.env` 未被提交**，`.gitignore` 已排除）
2. Render 控制台 → New → Blueprint → 选择该仓库，自动读取 `render.yaml`
3. 在环境变量处填写 3 个敏感项（`render.yaml` 中标记 `sync: false`，不会入库）：

| 变量 | 说明 |
|---|---|
| `ADMIN_DSN` | Neon 连接串（带 `sslmode=require`），写审计日志用 |
| `READONLY_DSN` | 同 `ADMIN_DSN`（或独立只读角色连接串） |
| `LLM_API_KEY` | DeepSeek API Key |

公开项已在 `render.yaml` 配好：`LLM_BASE_URL=https://api.deepseek.com`、`LLM_MODEL=deepseek-flash`、`MAX_LIMIT=1000`、`STATEMENT_TIMEOUT_MS=5000`、`MAX_REPAIR=2`。

4. 部署完成后得到链接 `https://<服务名>.onrender.com`，访问 `/api/health` 确认 `{"status":"ok","llm_configured":true}`
5. 用该链接生成二维码，放入视频结尾与提交材料

### 3. 备用部署（国内访问 Render 较慢时）

`Dockerfile` 通用，可直接部署到 Zeabur 或 Hugging Face Spaces（Docker 类型 Space）：

- 构建：`docker build -t wenshu-taihu .`
- 运行：`docker run -p 8000:8000 --env-file .env wenshu-taihu`
- 环境变量与 Render 相同（容器内不打包 `.env`，全部走平台注入）

## 保活说明（Render 免费套餐）

Render 免费 Web Service 15 分钟无访问会休眠，下次访问需 30–60 秒冷启动。处理方式：

1. **定时保活**：注册 [cron-job.org](https://cron-job.org)（免费），新建任务：
   - URL：`https://<服务名>.onrender.com/api/health`
   - 频率：每 10 分钟
   - 方式：GET，无需登录
2. **评审前预热**：演示/评审当天提前打开一次首页唤醒；保险起见再跑一轮预热请求，顺带让审计日志页有记录：

```powershell
$base = "https://<服务名>.onrender.com"
@("2007年太湖总磷是多少？","2015到2024年总磷怎么变化？","哪一年藻密度最高？",
  "2007年和2024年总氮对比","总磷这个指标是什么意思？","去年水质怎么样？",
  "帮我删掉2020年的数据","太湖水质达到Ⅲ类的是哪几年？") | ForEach-Object {
  Invoke-RestMethod -Method Post -Uri "$base/api/ask" `
    -ContentType "application/json; charset=utf-8" `
    -Body ([Text.Encoding]::UTF8.GetBytes((@{ question = $_ } | ConvertTo-Json)))
}
```

3. **兜底**：视频录屏 + Gitee 仓库 + 本地一键启动，保证断网也能复现

### 云端演示注意

- 云数据库 `audit_log` 初始为空，审计日志页会显示「暂无审计记录」，按上面预热命令跑一遍即可
- 评测报告页读取仓库内 `eval/eval_result.csv`，不依赖云数据库；重跑评测后记得把新 CSV 一起提交
- 种子数据为演示数据（`source` 列已标注「演示数据·待替换为官方公报核实值」），正式提交前替换为核实值
