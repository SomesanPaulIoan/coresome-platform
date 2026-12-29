-- SELECT FOR UPDATE requires UPDATE on at least one column. The sole legal value
-- of the primary key is 1. The application cannot replace or edit the owner ID.
BEGIN;
SET LOCAL lock_timeout='2s';
REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON discovery_owner FROM coresome_commercial_app;
GRANT UPDATE(singleton) ON discovery_owner TO coresome_commercial_app;
SET LOCAL ROLE coresome_commercial_app;
DO $$
BEGIN
    PERFORM singleton FROM discovery_owner WHERE singleton=1 FOR UPDATE;
    IF NOT FOUND OR has_column_privilege(current_user, 'discovery_owner', 'user_id', 'UPDATE')
       OR has_table_privilege(current_user, 'discovery_owner', 'INSERT,DELETE,TRUNCATE,UPDATE') THEN
        RAISE EXCEPTION 'Invalid discovery owner protection';
    END IF;
END $$;
COMMIT;
