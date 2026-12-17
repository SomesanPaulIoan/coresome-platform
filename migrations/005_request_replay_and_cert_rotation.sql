ALTER TABLE hosts
ADD COLUMN previous_cert_fingerprint TEXT;

ALTER TABLE hosts
ADD COLUMN previous_cert_valid_until REAL;

CREATE UNIQUE INDEX idx_hosts_previous_cert_fingerprint
ON hosts(previous_cert_fingerprint)
WHERE previous_cert_fingerprint IS NOT NULL;

CREATE TABLE request_nonces (
    host_id TEXT NOT NULL REFERENCES hosts(host_id) ON DELETE CASCADE,
    nonce TEXT NOT NULL,
    seen_at REAL NOT NULL,
    PRIMARY KEY (host_id, nonce)
);

CREATE INDEX idx_request_nonces_seen
ON request_nonces(seen_at);
