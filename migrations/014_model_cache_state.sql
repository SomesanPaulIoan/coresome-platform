ALTER TABLE hosts
ADD COLUMN model_cache_json TEXT NOT NULL DEFAULT '{}';

ALTER TABLE allocations
ADD COLUMN model_cache_json TEXT NOT NULL DEFAULT '[]';

ALTER TABLE allocations
ADD COLUMN model_id TEXT;

ALTER TABLE instances
ADD COLUMN model_id TEXT;
