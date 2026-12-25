-- PostgreSQL mirror of commercial/migrations/049_founding_beta_invitations.sql.
-- Historical campaign limit values remain as audit history and are no longer
-- read or enforced. Optional limits are controlled by administrators.

ALTER TABLE promotion_campaigns
ADD COLUMN invitation_limit BIGINT
CHECK (invitation_limit IS NULL OR invitation_limit > 0);

ALTER TABLE promotion_campaigns
ADD COLUMN redemption_limit BIGINT
CHECK (redemption_limit IS NULL OR redemption_limit > 0);

ALTER TABLE promotion_campaigns
ADD COLUMN face_value_limit_units BIGINT
CHECK (face_value_limit_units IS NULL OR face_value_limit_units > 0);

ALTER TABLE promotion_campaigns
ADD COLUMN invitation_message_template TEXT NOT NULL DEFAULT '';

DROP TRIGGER promotion_campaign_limits_immutable ON promotion_campaigns;
DROP FUNCTION coresome_promotion_campaign_limits_immutable();
DROP TRIGGER promotion_campaign_invitation_limit ON invitations;
DROP FUNCTION coresome_promotion_invitation_limit();
DROP TRIGGER promotion_campaign_redemption_limit ON promotional_credit_grants;
DROP FUNCTION coresome_promotion_redemption_limit();

CREATE TABLE promotion_batches (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL,
    label TEXT NOT NULL,
    requested_count BIGINT NOT NULL CHECK (requested_count > 0),
    created_count BIGINT NOT NULL CHECK (created_count > 0),
    expires_at DOUBLE PRECISION NOT NULL,
    created_by TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_promotion_batches_campaign
ON promotion_batches(campaign_id, created_at DESC);

CREATE TRIGGER promotion_batches_no_delete
BEFORE DELETE ON promotion_batches
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();

CREATE TABLE beta_activation_acknowledgements (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    scope TEXT NOT NULL CHECK (scope = 'RESTRICTED_BETA'),
    limitations_version TEXT NOT NULL,
    independent_security_audit_status TEXT NOT NULL
        CHECK (independent_security_audit_status = 'SCHEDULED_NOT_COMPLETED'),
    unrestricted_public_launch_ready INTEGER NOT NULL DEFAULT 0
        CHECK (unrestricted_public_launch_ready = 0),
    acknowledgements_json TEXT NOT NULL DEFAULT '{}',
    acknowledged_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX idx_beta_activation_campaign
ON beta_activation_acknowledgements(campaign_id, acknowledged_at DESC);

CREATE TRIGGER beta_activation_acknowledgements_append_only
BEFORE UPDATE OR DELETE ON beta_activation_acknowledgements
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();

CREATE TABLE promotion_access_controls (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    redemptions_enabled INTEGER NOT NULL DEFAULT 1
        CHECK (redemptions_enabled IN (0, 1)),
    beta_provisioning_enabled INTEGER NOT NULL DEFAULT 1
        CHECK (beta_provisioning_enabled IN (0, 1)),
    reason TEXT NOT NULL DEFAULT '',
    updated_by TEXT,
    updated_at DOUBLE PRECISION,
    version BIGINT NOT NULL DEFAULT 1
);

INSERT INTO promotion_access_controls(
    id, redemptions_enabled, beta_provisioning_enabled, reason,
    updated_by, updated_at, version
) VALUES (1, 1, 1, '', NULL, NULL, 1);

CREATE TRIGGER promotion_access_controls_no_delete
BEFORE DELETE ON promotion_access_controls
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();

CREATE OR REPLACE FUNCTION coresome_promotion_campaign_credit_fixed()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.credit_units <> 1000000000 THEN
        RAISE EXCEPTION 'promotional invitations must grant exactly USD 10.00'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_credit_fixed
BEFORE INSERT ON promotion_campaigns
FOR EACH ROW EXECUTE FUNCTION coresome_promotion_campaign_credit_fixed();

CREATE OR REPLACE FUNCTION coresome_promotion_financial_terms_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.credit_units IS DISTINCT FROM NEW.credit_units
       OR OLD.invitation_expires_days IS DISTINCT FROM NEW.invitation_expires_days
       OR OLD.credit_expires_days IS DISTINCT FROM NEW.credit_expires_days THEN
        RAISE EXCEPTION 'campaign financial terms are immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_financial_terms_immutable
BEFORE UPDATE ON promotion_campaigns
FOR EACH ROW EXECUTE FUNCTION coresome_promotion_financial_terms_immutable();

CREATE OR REPLACE FUNCTION coresome_promotion_invitation_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    campaign promotion_campaigns%ROWTYPE;
    issued BIGINT;
BEGIN
    SELECT * INTO campaign
    FROM promotion_campaigns
    WHERE id = NEW.campaign_id
    FOR UPDATE;
    IF NOT FOUND OR campaign.enabled <> 1 OR campaign.archived_at IS NOT NULL THEN
        RAISE EXCEPTION 'campaign is not active' USING ERRCODE = '23514';
    END IF;
    IF NEW.promo_credit_units <> 1000000000 THEN
        RAISE EXCEPTION 'promotional invitations must grant exactly USD 10.00'
            USING ERRCODE = '23514';
    END IF;
    IF campaign.invitation_limit IS NOT NULL THEN
        SELECT count(*) INTO issued
        FROM invitations
        WHERE campaign_id = NEW.campaign_id;
        IF issued >= campaign.invitation_limit THEN
            RAISE EXCEPTION 'campaign invitation limit reached'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_invitation_guard
BEFORE INSERT ON invitations
FOR EACH ROW
WHEN (NEW.campaign_id IS NOT NULL)
EXECUTE FUNCTION coresome_promotion_invitation_guard();

CREATE OR REPLACE FUNCTION coresome_promotion_redemption_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    campaign promotion_campaigns%ROWTYPE;
    redemptions_allowed INTEGER;
    redeemed BIGINT;
    granted_units BIGINT;
BEGIN
    SELECT * INTO campaign
    FROM promotion_campaigns
    WHERE id = NEW.campaign_id
    FOR UPDATE;
    IF NOT FOUND OR campaign.enabled <> 1 OR campaign.archived_at IS NOT NULL THEN
        RAISE EXCEPTION 'campaign is not active' USING ERRCODE = '23514';
    END IF;
    SELECT redemptions_enabled INTO redemptions_allowed
    FROM promotion_access_controls
    WHERE id = 1
    FOR SHARE;
    IF COALESCE(redemptions_allowed, 0) <> 1 THEN
        RAISE EXCEPTION 'invitation redemptions are suspended'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.initial_units <> 1000000000 THEN
        RAISE EXCEPTION 'promotional grants must equal exactly USD 10.00'
            USING ERRCODE = '23514';
    END IF;
    SELECT count(*), COALESCE(SUM(initial_units), 0)
    INTO redeemed, granted_units
    FROM promotional_credit_grants
    WHERE campaign_id = NEW.campaign_id;
    IF campaign.redemption_limit IS NOT NULL
       AND redeemed >= campaign.redemption_limit THEN
        RAISE EXCEPTION 'campaign redemption limit reached'
            USING ERRCODE = '23514';
    END IF;
    IF campaign.face_value_limit_units IS NOT NULL
       AND granted_units + NEW.initial_units > campaign.face_value_limit_units THEN
        RAISE EXCEPTION 'campaign promotional face-value limit reached'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER promotion_campaign_redemption_guard
BEFORE INSERT ON promotional_credit_grants
FOR EACH ROW
WHEN (COALESCE(NEW.campaign_id, '') <> '')
EXECUTE FUNCTION coresome_promotion_redemption_guard();

UPDATE promotion_campaigns
SET name = 'Coresome Founding Beta',
    notes = CASE
        WHEN notes = '' THEN 'Restricted invitation-only Founding Beta. Independent external security review is scheduled before unrestricted public launch and has not been completed.'
        ELSE notes
    END,
    invitation_message_template = 'Hi!

I''m Paul, the founder of Coresome, a new European GPU cloud platform that I''m building with a simple vision: making powerful GPU infrastructure more accessible, affordable and enjoyable for developers, researchers and teams working with AI.

We''ve built our own infrastructure from the ground up, offering dedicated GPU resources, ready-to-use machine learning environments, direct SSH access, JupyterLab and transparent, usage-based pricing.

For our Founding Beta, we''re making 20 GPUs available:

- 11 × NVIDIA RTX 5080
- 5 × NVIDIA RTX 4090
- 4 × NVIDIA RTX 4080

We''re already prepared to expand to 40 GPUs for our full commercial launch, with an additional 8 RTX 5080s, 6 RTX 4090s and 6 RTX 3090s.

Looking further ahead, we''re aiming to reach 70 GPUs by mid-February 2027, ideally by adding another 30 RTX 5080s with 24 GB of VRAM — assuming the rumored models become available. Fingers crossed!

As we''re welcoming our first users, I''d genuinely love for you to be part of this journey.

As a welcome gift, I''d like to offer you $10 in complimentary GPU compute credits, with no obligation to make a purchase. Whether you''re training models, running inference or experimenting with new ideas, I''d love for you to give Coresome a try.

Here''s your personal invitation: [Invitation Link]

We''re at the beginning of something exciting, and I want Coresome to grow alongside the people who actually use it. Your experience, feedback and ideas would mean a great deal to me personally.

Thank you for taking the time to read this. I hope to welcome you to the Coresome ecosystem!

Warm regards,

Paul-Ioan Someșan
Founder, Coresome
https://coresome.eu'
WHERE id = 'founding-beta-001';
