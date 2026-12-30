-- Read with the existing private, read-only operator path. Each Ready interval
-- must have exactly one corresponding completed GPU preparation. Stop releases
-- a storage-only instance's first claim, so its final GPU list is insufficient.
SELECT json_agg(row_to_json(r) ORDER BY r.started_at)
FROM (
    SELECT i.host_id AS rig,
           left(encode(sha256(convert_to(i.id, 'UTF8')), 'hex'), 16) AS workspace,
           left(encode(sha256(convert_to(c.payload_json::jsonb->'gpu_uuids'->>0, 'UTF8')), 'hex'), 16) AS device,
           jsonb_array_length(c.payload_json::jsonb->'gpu_uuids') AS devices,
           c.state AS preparation, c.completed_at AS prepared_at, u.started_at, u.stopped_at, i.status,
           i.storage_state, u.gpu_count
      FROM instances i
      JOIN (SELECT *, lag(stopped_at) OVER (PARTITION BY instance_id ORDER BY started_at) AS prior_stop
              FROM usage_intervals) u ON u.instance_id = i.id
      LEFT JOIN commands c ON c.instance_id = u.instance_id
        AND c.allocation_id = u.allocation_id AND c.kind = 'prepare_gpus'
        AND c.completed_at <= u.started_at AND c.completed_at > coalesce(u.prior_stop, 0)
     WHERE i.name ~ '^image282-[a-f0-9-]+$'
) r;
