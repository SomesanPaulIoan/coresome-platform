ALTER TABLE hosts
ADD COLUMN storage_customer_materialized_bytes INTEGER NOT NULL DEFAULT 0;

ALTER TABLE hosts
ADD COLUMN storage_unmaterialized_reserved_bytes INTEGER NOT NULL DEFAULT 0;
