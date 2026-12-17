ALTER TABLE hosts ADD COLUMN storage_total_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_available_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_root_used_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_docker_used_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_docker_images_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_docker_containers_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_docker_volumes_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_docker_build_cache_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_docker_backing_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_infrastructure_used_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_customer_reserved_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_customer_actual_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_unused_reserved_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_uncommitted_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE hosts ADD COLUMN storage_updated_at REAL;
ALTER TABLE hosts ADD COLUMN topology_json TEXT NOT NULL DEFAULT '{}';

ALTER TABLE allocations ADD COLUMN storage_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE instances ADD COLUMN storage_bytes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE instance_metrics ADD COLUMN storage_used_bytes INTEGER;
ALTER TABLE usage_intervals ADD COLUMN storage_bytes INTEGER NOT NULL DEFAULT 0;

ALTER TABLE gpus ADD COLUMN topology_json TEXT NOT NULL DEFAULT '{}';

UPDATE allocations
SET storage_bytes = CAST(disk_gb AS INTEGER) * 1073741824
WHERE storage_bytes = 0;

UPDATE instances
SET storage_bytes = CAST(disk_gb AS INTEGER) * 1073741824
WHERE storage_bytes = 0;

UPDATE usage_intervals
SET storage_bytes = CAST(disk_gb AS INTEGER) * 1073741824
WHERE storage_bytes = 0;
