-- Keep revoked promotional grants in the financial audit trail while allowing
-- one current active grant after an owner-approved invitation reset.

ALTER TABLE promotional_credit_grants
DROP CONSTRAINT promotional_credit_grants_invitation_hash_key;

CREATE UNIQUE INDEX uq_promotional_grant_active_invitation
ON promotional_credit_grants(invitation_hash)
WHERE revoked_at IS NULL;
