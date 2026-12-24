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

CREATE OR REPLACE FUNCTION coresome_promotion_campaign_limits_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.credit_units IS DISTINCT FROM NEW.credit_units
       OR OLD.invitation_expires_days IS DISTINCT FROM NEW.invitation_expires_days
       OR OLD.credit_expires_days IS DISTINCT FROM NEW.credit_expires_days
       OR OLD.max_invitations IS DISTINCT FROM NEW.max_invitations
       OR OLD.max_redemptions IS DISTINCT FROM NEW.max_redemptions
       OR OLD.max_face_value_units IS DISTINCT FROM NEW.max_face_value_units THEN
        RAISE EXCEPTION 'campaign financial limits are immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_limits_immutable
BEFORE UPDATE ON promotion_campaigns
FOR EACH ROW EXECUTE FUNCTION coresome_promotion_campaign_limits_immutable();

CREATE OR REPLACE FUNCTION coresome_promotion_invitation_limit()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    campaign promotion_campaigns%ROWTYPE;
    issued BIGINT;
BEGIN
    SELECT * INTO campaign
    FROM promotion_campaigns
    WHERE id = NEW.campaign_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'campaign does not exist' USING ERRCODE = '23514';
    END IF;
    IF campaign.enabled <> 1 OR campaign.archived_at IS NOT NULL THEN
        RAISE EXCEPTION 'campaign is not active' USING ERRCODE = '23514';
    END IF;
    SELECT count(*) INTO issued
    FROM invitations
    WHERE campaign_id = NEW.campaign_id;
    IF issued >= campaign.max_invitations THEN
        RAISE EXCEPTION 'campaign invitation limit reached'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.promo_credit_units <= 0
       OR NEW.promo_credit_units > campaign.credit_units THEN
        RAISE EXCEPTION 'invitation credit exceeds campaign grant limit'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_invitation_limit
BEFORE INSERT ON invitations
FOR EACH ROW
WHEN (NEW.campaign_id IS NOT NULL)
EXECUTE FUNCTION coresome_promotion_invitation_limit();

CREATE OR REPLACE FUNCTION coresome_promotion_redemption_limit()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    campaign promotion_campaigns%ROWTYPE;
    redeemed BIGINT;
    granted_units BIGINT;
BEGIN
    SELECT * INTO campaign
    FROM promotion_campaigns
    WHERE id = NEW.campaign_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'campaign does not exist' USING ERRCODE = '23514';
    END IF;
    IF campaign.enabled <> 1 OR campaign.archived_at IS NOT NULL THEN
        RAISE EXCEPTION 'campaign is not active' USING ERRCODE = '23514';
    END IF;
    SELECT count(*), COALESCE(SUM(initial_units), 0)
    INTO redeemed, granted_units
    FROM promotional_credit_grants
    WHERE campaign_id = NEW.campaign_id;
    IF redeemed >= campaign.max_redemptions THEN
        RAISE EXCEPTION 'campaign redemption limit reached'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.initial_units <= 0
       OR NEW.initial_units > campaign.credit_units THEN
        RAISE EXCEPTION 'grant exceeds campaign per-redemption limit'
            USING ERRCODE = '23514';
    END IF;
    IF granted_units + NEW.initial_units > campaign.max_face_value_units THEN
        RAISE EXCEPTION 'campaign promotional face-value limit reached'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_redemption_limit
BEFORE INSERT ON promotional_credit_grants
FOR EACH ROW
WHEN (COALESCE(NEW.campaign_id, '') <> '')
EXECUTE FUNCTION coresome_promotion_redemption_limit();

CREATE OR REPLACE FUNCTION coresome_promotion_invitation_terms_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.campaign_id IS NOT NULL AND (
        NEW.campaign_id IS DISTINCT FROM OLD.campaign_id
        OR NEW.batch_id IS DISTINCT FROM OLD.batch_id
        OR NEW.promo_credit_units IS DISTINCT FROM OLD.promo_credit_units
        OR NEW.promo_valid_days IS DISTINCT FROM OLD.promo_valid_days
    ) THEN
        RAISE EXCEPTION 'campaign invitation terms are immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_invitations_immutable
BEFORE UPDATE ON invitations
FOR EACH ROW EXECUTE FUNCTION coresome_promotion_invitation_terms_immutable();

CREATE OR REPLACE FUNCTION coresome_promotion_invitations_no_delete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.campaign_id IS NOT NULL THEN
        RAISE EXCEPTION 'campaign invitations are retained for audit'
            USING ERRCODE = '55000';
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER promotion_campaign_invitations_no_delete
BEFORE DELETE ON invitations
FOR EACH ROW EXECUTE FUNCTION coresome_promotion_invitations_no_delete();

CREATE OR REPLACE FUNCTION coresome_promotion_grant_terms_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.campaign_id IS DISTINCT FROM OLD.campaign_id
       OR NEW.invitation_hash IS DISTINCT FROM OLD.invitation_hash
       OR NEW.initial_units IS DISTINCT FROM OLD.initial_units THEN
        RAISE EXCEPTION 'promotional grant terms are immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotional_grant_campaign_terms_immutable
BEFORE UPDATE ON promotional_credit_grants
FOR EACH ROW EXECUTE FUNCTION coresome_promotion_grant_terms_immutable();
