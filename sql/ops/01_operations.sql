CREATE TABLE IF NOT EXISTS ops.ingested_files (
  file_hash STRING NOT NULL, source_file STRING, dataset STRING, contract STRING, status STRING, rows_received INT64,
  detail STRING, batch_id STRING, processed_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
  batch_id STRING NOT NULL, trigger_source STRING, status STRING, started_at TIMESTAMP, finished_at TIMESTAMP, duration_seconds FLOAT64,
  files_processed INT64, files_skipped INT64, files_rejected INT64, records_received INT64, records_processed INT64, records_rejected INT64,
  records_duplicate INT64, error STRING
);
CREATE TABLE IF NOT EXISTS ops.validation_errors (
  batch_id STRING NOT NULL, dataset STRING, reason_code STRING, record_count INT64
);
CREATE TABLE IF NOT EXISTS ops.quality_results (
  batch_id STRING NOT NULL, check_name STRING, passed BOOL, failures INT64, checked_at TIMESTAMP
);
-- markets: comma-separated market ids, or * for all.
CREATE TABLE IF NOT EXISTS ops.app_users (
  email STRING NOT NULL, display_name STRING, role STRING, markets STRING, active BOOL, session_version INT64, updated_by STRING, updated_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ops.audit_log (
  event_time TIMESTAMP NOT NULL, actor STRING, role STRING, action STRING, target STRING, outcome STRING, detail STRING, request_id STRING
)
PARTITION BY DATE(event_time);
CREATE TABLE IF NOT EXISTS ops.reports (
  report_id STRING NOT NULL, title STRING, period_start DATE, period_end DATE, created_by STRING, scope STRING, created_at TIMESTAMP, mode STRING,
  body_markdown STRING, facts_json STRING
);
