-- Normalize legacy System rows to the application default, Dark. Runtime DML
-- stays within the least-privilege application role; schema ownership is not
-- required for this data migration.

UPDATE users
SET theme_preference = 'dark'
WHERE theme_preference = 'system' OR theme_preference IS NULL;
