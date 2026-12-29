-- =============================================================
-- 《问数·太湖》数据库初始化脚本（PostgreSQL 16）
-- 使用方式：
--   1) 创建数据库：createdb -U postgres -E UTF8 wenshu_taihu
--   2) 初始化结构：psql -U postgres -d wenshu_taihu -f sql/init_db.sql
--   3) 灌入种子数据：psql -U postgres -d wenshu_taihu -f sql/seed.sql
-- 说明：脚本可重复执行（IF NOT EXISTS / OR REPLACE）
-- =============================================================

BEGIN;

-- 1) 事实表：水质年度数据
CREATE TABLE IF NOT EXISTS dw_water_quality (
  year              INT PRIMARY KEY,
  region            TEXT NOT NULL DEFAULT '太湖',
  total_phosphorus  NUMERIC(6,3),
  total_nitrogen    NUMERIC(6,2),
  algae_density     NUMERIC(8,1),
  transparency      NUMERIC(5,2),
  water_class       TEXT,
  source            TEXT
);
COMMENT ON TABLE dw_water_quality IS '太湖水质年度事实表（演示用种子数据，数值待替换为官方公报核实值）';

-- 2) 口径词典（系统壁垒核心：指标定义 / 单位 / 计算口径）
CREATE TABLE IF NOT EXISTS dim_metric (
  metric_code TEXT PRIMARY KEY,
  metric_name TEXT NOT NULL,
  unit        TEXT,
  definition  TEXT,
  calc_rule   TEXT,
  source_org  TEXT,
  keywords    TEXT
);
COMMENT ON TABLE dim_metric IS '指标口径词典，供口径检索与 Prompt 注入使用';

-- 3) 治理事件表
CREATE TABLE IF NOT EXISTS fact_events (
  id          INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  year        INT NOT NULL,
  event_name  TEXT NOT NULL,
  description TEXT,
  source      TEXT
);

-- 4) 审计日志（每次提问/SQL/耗时/状态留痕）
CREATE TABLE IF NOT EXISTS audit_log (
  id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  question   TEXT NOT NULL,
  intent     TEXT,
  sql_text   TEXT,
  status     TEXT,
  repaired   BOOLEAN DEFAULT FALSE,
  row_count  INT,
  latency_ms INT,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 5) 评测结果表（20 题评测集运行结果落库）
CREATE TABLE IF NOT EXISTS eval_result (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  question_id INT,
  question    TEXT,
  intent      TEXT,
  sql_text    TEXT,
  answer      TEXT,
  latency_ms  INT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

-- 6) 只读视图（只暴露问答需要的字段）
CREATE OR REPLACE VIEW v_water_yearly AS
SELECT year, region, total_phosphorus, total_nitrogen,
       algae_density, transparency, water_class, source
FROM dw_water_quality;

-- 7) 只读角色（Executor 专用；部署前请修改密码）
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'qa_readonly') THEN
    CREATE ROLE qa_readonly LOGIN PASSWORD 'qa_readonly_demo';
  END IF;
END $$;

GRANT CONNECT ON DATABASE wenshu_taihu TO qa_readonly;
GRANT USAGE ON SCHEMA public TO qa_readonly;
GRANT SELECT ON v_water_yearly, dim_metric, fact_events TO qa_readonly;

COMMIT;
