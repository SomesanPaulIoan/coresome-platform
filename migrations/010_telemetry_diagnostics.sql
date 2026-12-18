ALTER TABLE gpus
ADD COLUMN gpu_utilization_reported_percent REAL;

ALTER TABLE gpus
ADD COLUMN gpu_utilization_quality TEXT NOT NULL DEFAULT 'unknown';

ALTER TABLE gpus
ADD COLUMN gpu_utilization_reason TEXT;

ALTER TABLE gpus
ADD COLUMN gpu_memory_utilization_percent REAL;

ALTER TABLE gpus
ADD COLUMN gpu_performance_state TEXT;

ALTER TABLE gpus
ADD COLUMN gpu_sm_clock_mhz INTEGER;

ALTER TABLE gpus
ADD COLUMN gpu_memory_clock_mhz INTEGER;

ALTER TABLE gpus
ADD COLUMN gpu_compute_process_count INTEGER;

ALTER TABLE gpus
ADD COLUMN telemetry_collected_at REAL;
