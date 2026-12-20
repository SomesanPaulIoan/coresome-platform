# Backup and Disaster Recovery

## Implemented backup set

The Rig 2 backup host streams a consistent snapshot from the VPS and encrypts
it outside the VPS failure domain. For the active PostgreSQL deployment the
encrypted archive contains:

- `postgres/control.dump` (hosts, GPUs, claims, allocations, ports, storage,
  usage, credentials and workspace leases);
- `postgres/commercial.dump` (accounts, invitations, pricing versions, catalog,
  qualification, deployments, simulated balances, real-credit ledger,
  payment/invoice state, support, audit events and MFA metadata);
- `postgres/gateway.dump` (browser grants/sessions, public SSH grants/leases
  and gateway audit);
- an integrity manifest with dump SHA-256 values and private reconciliation
  metrics;
- control, commercial, and gateway configuration files;
- service DSN files inside the encrypted archive;
- control CA/server PKI and the distinct loopback service tokens;
- gateway TLS key/certificate and commercial gateway credentials.

When the service drop-ins select SQLite, the exporter uses the fallback
`control.db`, `commercial.db`, `gateway.db` online-backup path instead.

Secrets exist only inside the encrypted archive and the root-only service
configuration locations. They are never written to Git, reports, or logs.

## Execution and encryption

`coresome-control-plane-backup.timer` runs daily at 03:17 UTC with a random
delay on Rig 2. The script:

1. detects the active service backend and writes either custom-format
   `pg_dump` files or SQLite online-backup snapshots into a temporary root-only
   directory on the VPS;
2. streams a tar archive over authenticated Tailscale SSH with strict host-key
   checking;
3. encrypts it on Rig 2 with GPG AES-256, SHA-512 S2K and a high iteration
   count before writing to disk;
4. verifies SHA-256 and decrypts only into a root-only temporary directory for
   the restore drill;
5. copies the encrypted archive and checksum over authenticated Tailscale SSH
   to Rig 4 in Năsăud, where it is stored mode `0600` without a decryption key;
6. compares the remote SHA-256 before publishing the verified status.

The encryption key is root-only at `/etc/coresome-backup/vps-config.key` on
Rig 2. Ciphertext escrow/key-recovery material remains on separate escrow
rigs and is not copied to Git or the VPS. Rig 4 holds ciphertext only.

## Automatic restore drill

`verify-control-plane-backup.py` runs after every backup. It rejects unsafe
archive paths, links and special files; verifies dump hashes; restores all
three PostgreSQL dumps into a disposable loopback-only PG 17 container (or
checks SQLite integrity in fallback mode); validates service config and secret
presence; checks financial reconciliation and restored foreign keys/triggers;
verifies the control/admin API; and live-starts a second controller on
ephemeral `127.0.0.2` ports using the restored database. It never starts two
production controllers.

The final PostgreSQL live drill on 2026-12-20 restored 4 hosts, 20 GPUs,
38 commercial users, exact simulated balance/billing reconciliation and all
gateway grants, then live-started the restored control plane:

```json
{
  "backup_integrity": "ok",
  "backup_format": "postgresql",
  "postgresql_integrity": "ok",
  "commercial_integrity": "ok",
  "gateway_integrity": "ok",
  "restored_hosts": 4,
  "restored_gpus": 20,
  "active_claims": 0,
  "admin_api": "healthy",
  "second_replica_verified": true
}
```

Evidence: [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md),
`docs/evidence/phase4-backup-status.json` and the service journal.

## Recovery objectives

With the current daily schedule:

- **Control/commercial/gateway RPO:** up to 24 hours for a total VPS loss;
  SQLite WAL protects committed transactions while the VPS remains healthy.
- **Measured drill time:** backup, checksum, restore integrity checks and
  isolated controller live-start complete in a few seconds for the current
  database sizes.
- **Practical RTO:** approximately 1-2 hours for a replacement VPS after
  provisioning, DNS/Tailscale enrollment, release installation, secret
  restoration, agent move one at a time and fresh validation. The measured
  software restore is much faster; external provisioning and validation are
  not included in the few-second drill.
- **Customer local workspaces:** excluded from VPS backups. A rig SSD failure
  loses workspaces on that rig; no NAS or cross-host copy exists.
- **Mining and model artifacts:** unallocated GPUs have independent mining
  units; public model cache revisions are checksum-verifiable and can be
  re-fetched. Private registry image layers are immutable but are not copied
  by this VPS database backup; an approved registry backup/registration
  target remains a launch task.

## Restore procedure

For a VPS loss after provisioning a replacement:

1. Keep all old controllers stopped; only one scheduler authority may run.
2. Decrypt the latest archive on the replacement in a root-only directory and
   verify its SHA-256 sidecar.
3. Restore `control.db`, `commercial.db` and `gateway.db` with owners/modes
   `0600` and the restored config/PKI/tokens in their isolated directories.
4. Generate a new server certificate SAN from the preserved CA if the IP
   changed; rotate the admin token and any transport credential that could
   have been exposed.
5. Start the control plane with no agents connected. Verify integrity,
   account/catalog counts, pricing, inventory and zero leaked claims.
6. Move agents one at a time. Agents retain local claims while disconnected;
   never release an uncertain GPU solely because the restored DB lacks a row.
7. Start commercial and gateway services only after control-plane health and
   token checks pass. Run a fresh encrypted backup and restore drill.

Rollback between releases uses the installers' pre-release SQLite snapshots
and immutable previous release symlinks. A failed backup never replaces the
last verified archive.

## Phase 4.1 production validation (2026-12-20)

Before the email/control/commercial rollout, Rig 2 ran the all-service
encrypted backup and restore drill at `20261220T113643Z`:

```text
/var/backups/coresome/vps/control-plane-20261220T113643Z.tar.gz.gpg
integrity=ok
restore_drill=ok
second_replica_verified=true
offsite_replicas=2
```

The control and commercial installers independently snapshotted their SQLite
databases before activating immutable releases:

```text
/var/backups/coresome-control/phase41-457e9c0-control-before.db
/var/backups/coresome-commercial/phase41-16650b5-commercial-before.db
```

The encrypted archive remains on Rig 2 and the independent Rig 4 ciphertext
replica; the decryption key remains outside both backup-data locations in the
approved key-escrow workflow. The automatic restore drill restored all three
databases, found 4 hosts/20 GPUs and zero active claims, and started an
isolated second controller without touching the production authority. No
customer workspace files are included in these backups.

The deployed monitor now checks the latest archive age and streaming SHA-256
checksum every minute. Its current report has `backup.ok=true`. The Phase 5.1
`alerts@coresome.eu` Purelymail credential is installed on Rig 2 and SMTP
login is verified; outbound notification delivery will become operational
after the owner saves the verified domain in Purelymail's Account Admin
portal.

## Retention and remaining gaps

No automatic deletion of old backups is enabled. That avoids deleting a
known-good copy during an incident. The owner should approve a retention
schedule (for example 30 daily, 12 monthly) after observing backup growth.

The remaining backup/DR gaps are: no tested key-recovery drill using the
escrowed key; no point-in-time WAL shipping; no registry-layer backup; and
no HA database. These are launch gates rather than claims of completion.
