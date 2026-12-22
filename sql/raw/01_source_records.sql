-- Grain: one row per physical row in a received file. Values are kept exactly as received.
CREATE TABLE IF NOT EXISTS raw.source_records (
  file_hash STRING NOT NULL,
  source_file STRING NOT NULL,
  dataset STRING NOT NULL,
  row_number INT64 NOT NULL,
  payload STRING NOT NULL,
  batch_id STRING NOT NULL,
  ingested_at TIMESTAMP NOT NULL
)
PARTITION BY DATE(ingested_at)
CLUSTER BY dataset, file_hash;
