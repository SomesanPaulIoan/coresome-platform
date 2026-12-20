-- The product exposes only Dark and Light. Normalize legacy System values so
-- every existing account resolves to a concrete two-state preference.

UPDATE users
SET theme_preference = 'dark'
WHERE theme_preference NOT IN ('light', 'dark') OR theme_preference IS NULL;
