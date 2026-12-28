-- Run read-only inside the commercial database. Do not emit account or deployment identifiers.
BEGIN READ ONLY;
WITH owned AS (
  SELECT d.id, d.user_id, CASE WHEN u.display_name='Coresome QA 243 A' THEN 'a' ELSE 'b' END AS qa, d.status, d.gpu_count, d.model_id, d.model, d.created_at,
         d.qualification_json::jsonb->>'creator_editor' AS editor,
         d.qualification_json::jsonb->'cache_revisions' AS revisions
  FROM deployments d JOIN users u ON u.id=d.user_id
  WHERE d.name ~ '^qa252-[0-9a-f]{8}-[0-9a-f]{3}$'
    AND u.role='customer' AND u.status='APPROVED' AND u.email_verified=1
    AND ((u.display_name='Coresome QA 243 A' AND u.email LIKE '%+coresome-qa243-a-%')
      OR (u.display_name='Coresome QA 243 B' AND u.email LIKE '%+coresome-qa243-b-%'))
), summaries AS (
  SELECT row_number() OVER (ORDER BY d.created_at) AS trial,
         d.model_id, d.model, d.gpu_count, d.status, d.editor, d.revisions, d.qa,
         count(*) FILTER (WHERE s.charge_kind='COMPUTE_RUNNING') AS ready_intervals,
         count(s.usage_interval_id) FILTER (WHERE s.stopped_at IS NULL) AS open_intervals,
         coalesce(sum(s.billable_seconds::numeric) FILTER (WHERE s.charge_kind='COMPUTE_RUNNING'),0) AS ready_seconds,
         coalesce(sum(s.cost_usd::numeric),0) AS internal_credit_usd,
         coalesce(json_agg(json_build_object('kind',s.charge_kind,'start',s.started_at,'stop',s.stopped_at,
             'seconds',s.billable_seconds,'cost_usd',s.cost_usd,'billed',s.billed)
             ORDER BY s.started_at,s.charge_kind) FILTER (WHERE s.usage_interval_id IS NOT NULL),'[]') AS intervals
  FROM owned d LEFT JOIN usage_snapshots s ON s.deployment_id=d.id AND s.user_id=d.user_id
  GROUP BY d.id,d.created_at,d.model_id,d.model,d.gpu_count,d.status,d.editor,d.revisions,d.qa
)
SELECT json_agg(summaries ORDER BY trial) FROM summaries;
ROLLBACK;
