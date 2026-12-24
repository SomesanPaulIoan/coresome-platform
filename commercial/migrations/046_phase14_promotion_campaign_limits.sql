-- Phase 14 database-enforced promotional campaign ceilings. Application
-- checks provide clear errors; these constraints and triggers preserve the
-- invitation, redemption and face-value limits even under direct retries.

ALTER TABLE promotion_campaigns
ADD COLUMN max_invitations BIGINT NOT NULL DEFAULT 200
CHECK (max_invitations BETWEEN 1 AND 200);

ALTER TABLE promotion_campaigns
ADD COLUMN max_redemptions BIGINT NOT NULL DEFAULT 200
CHECK (max_redemptions BETWEEN 1 AND 200);

ALTER TABLE promotion_campaigns
ADD COLUMN max_face_value_units BIGINT NOT NULL DEFAULT 200000000000000
CHECK (max_face_value_units > 0);

UPDATE promotion_campaigns
SET max_face_value_units = credit_units * max_redemptions;

CREATE TRIGGER promotion_campaign_limits_immutable
BEFORE UPDATE OF
    credit_units, invitation_expires_days, credit_expires_days,
    max_invitations, max_redemptions, max_face_value_units
ON promotion_campaigns
FOR EACH ROW
WHEN OLD.credit_units <> NEW.credit_units
  OR OLD.invitation_expires_days <> NEW.invitation_expires_days
  OR OLD.credit_expires_days <> NEW.credit_expires_days
  OR OLD.max_invitations <> NEW.max_invitations
  OR OLD.max_redemptions <> NEW.max_redemptions
  OR OLD.max_face_value_units <> NEW.max_face_value_units
BEGIN
    SELECT RAISE(ABORT, 'campaign financial limits are immutable');
END;

CREATE TRIGGER promotion_campaign_invitation_limit
BEFORE INSERT ON invitations
FOR EACH ROW
WHEN NEW.campaign_id IS NOT NULL
BEGIN
    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1 FROM promotion_campaigns
            WHERE id = NEW.campaign_id
              AND enabled = 1
              AND archived_at IS NULL
        ) THEN RAISE(ABORT, 'campaign is not active')
    END;
    SELECT CASE
        WHEN (
            SELECT count(*) FROM invitations
            WHERE campaign_id = NEW.campaign_id
        ) >= (
            SELECT max_invitations FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) THEN RAISE(ABORT, 'campaign invitation limit reached')
    END;
    SELECT CASE
        WHEN NEW.promo_credit_units <= 0
          OR NEW.promo_credit_units > (
              SELECT credit_units FROM promotion_campaigns
              WHERE id = NEW.campaign_id
          ) THEN RAISE(ABORT, 'invitation credit exceeds campaign grant limit')
    END;
END;

CREATE TRIGGER promotion_campaign_redemption_limit
BEFORE INSERT ON promotional_credit_grants
FOR EACH ROW
WHEN COALESCE(NEW.campaign_id, '') <> ''
BEGIN
    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1 FROM promotion_campaigns
            WHERE id = NEW.campaign_id
              AND enabled = 1
              AND archived_at IS NULL
        ) THEN RAISE(ABORT, 'campaign is not active')
    END;
    SELECT CASE
        WHEN (
            SELECT count(*) FROM promotional_credit_grants
            WHERE campaign_id = NEW.campaign_id
        ) >= (
            SELECT max_redemptions FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) THEN RAISE(ABORT, 'campaign redemption limit reached')
    END;
    SELECT CASE
        WHEN NEW.initial_units <= 0
          OR NEW.initial_units > (
              SELECT credit_units FROM promotion_campaigns
              WHERE id = NEW.campaign_id
          ) THEN RAISE(ABORT, 'grant exceeds campaign per-redemption limit')
    END;
    SELECT CASE
        WHEN (
            SELECT COALESCE(SUM(initial_units), 0)
            FROM promotional_credit_grants
            WHERE campaign_id = NEW.campaign_id
        ) + NEW.initial_units > (
            SELECT max_face_value_units FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) THEN RAISE(ABORT, 'campaign promotional face-value limit reached')
    END;
END;

CREATE TRIGGER promotion_campaign_invitations_immutable
BEFORE UPDATE OF campaign_id, batch_id, promo_credit_units, promo_valid_days
ON invitations
FOR EACH ROW
WHEN OLD.campaign_id IS NOT NULL
 AND (
     NEW.campaign_id IS NOT OLD.campaign_id
     OR NEW.batch_id IS NOT OLD.batch_id
     OR NEW.promo_credit_units <> OLD.promo_credit_units
     OR NEW.promo_valid_days <> OLD.promo_valid_days
 )
BEGIN
    SELECT RAISE(ABORT, 'campaign invitation terms are immutable');
END;

CREATE TRIGGER promotion_campaign_invitations_no_delete
BEFORE DELETE ON invitations
FOR EACH ROW
WHEN OLD.campaign_id IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'campaign invitations are retained for audit');
END;

CREATE TRIGGER promotional_grant_campaign_terms_immutable
BEFORE UPDATE OF campaign_id, invitation_hash, initial_units
ON promotional_credit_grants
FOR EACH ROW
WHEN NEW.campaign_id IS NOT OLD.campaign_id
  OR NEW.invitation_hash IS NOT OLD.invitation_hash
  OR NEW.initial_units <> OLD.initial_units
BEGIN
    SELECT RAISE(ABORT, 'promotional grant terms are immutable');
END;
