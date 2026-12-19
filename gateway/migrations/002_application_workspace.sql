ALTER TABLE access_grants
ADD COLUMN application_kind TEXT;

ALTER TABLE browser_sessions
ADD COLUMN application_kind TEXT;
