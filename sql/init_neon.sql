-- =============================================================
-- 《问数·太湖》数据库初始化脚本（Neon 云 PostgreSQL 兼容版）
-- 与 sql/init_db.sql 的差异：
--   1) 去掉本地专用的 CREATE ROLE / GRANT 段（Neon 上通常无权限建角色）
--   2) 数据库名固定为 Neon 默认的 neondb，无需 createdb
-- 使用方式：
--   1) Neon 控制台 → SQL Editor，粘贴本文件全部内容执行
--   2) 再执行 sql/seed.sql 灌入种子数据（可重复执行）
--   3) 应用侧 ADMIN_DSN 与 READONLY_DSN 先配同一个 Neon 连接串
--      （SQL Guard 只读校验仍然生效；只读角色作为本地演示亮点说明）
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

COMMIT;

-- -------------------------------------------------------------
-- 可选：在 Neon 上创建独立只读角色（需当前连接用户具备建角色权限，
-- 若执行报错可跳过，ADMIN_DSN 与 READONLY_DSN 配同一连接串即可）
-- -------------------------------------------------------------
-- CREATE ROLE qa_readonly LOGIN PASSWORD '换成你的强密码';
-- GRANT CONNECT ON DATABASE neondb TO qa_readonly;
-- GRANT USAGE ON SCHEMA public TO qa_readonly;
-- GRANT SELECT ON v_water_yearly, dim_metric, fact_events TO qa_readonly;
