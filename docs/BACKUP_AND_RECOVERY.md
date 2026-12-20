# Backup and Recovery

## Backup layers

### Pre-change production baseline

Before mutating the VPS, Rig 2 created three AES-256 encrypted snapshots:

1. `zecelaexamene.ro` application/configuration tree plus relevant systemd,
   Docker, SSH, networking, and legacy CloudGaming configuration;
2. Docker runtime metadata;
3. the stopped-consistency Phase 1 controller database and PKI.

The production configuration archive is approximately 349 MiB encrypted. It
was integrity-tested by decrypting to a stream and checking the compressed
tar without writing plaintext to a persistent file.

### Current control-plane backup

`coresome-control-plane-backup.timer` runs daily at 03:17 UTC with a random
delay. It invokes an encrypted backup and restore drill on Rig 2, offsite from
the VPS.

The backup pipeline:

1. connects to the VPS over authenticated Tailscale SSH with strict host-key
   checking;
2. uses SQLite's online backup API to make transactionally consistent
   snapshots of control, commercial and gateway databases;
3. includes their configuration, tokens, certificates and private keys in a
   streaming tar;
4. encrypts on Rig 2 with GPG AES-256, SHA-512 S2K, and a high iteration count;
5. writes the encrypted artifact and SHA-256 sidecar to
   `/var/backups/coresome/vps/` and copies both over SSH to Rig 4's
   `/home/paul-ioan-somesan-rig-ai-4/coresome-backup-replica/` at mode 0600,
   comparing remote and local SHA-256;
6. deletes the temporary plaintext snapshots on the VPS and does not place a
   backup copy on the VPS.

The 48-byte random passphrase is root-only at
`/etc/coresome-backup/vps-config.key` on Rig 2. It is not in Git, logs, or the
VPS. Rig 4 stores ciphertext only; no decryption key is copied there. The
separate escrow-rig key material is not a substitute for the Rig 4 ciphertext
replica.

## Automatic restore drill

Every backup must pass `verify-control-plane-backup.py` before the service
reports success:

1. decrypt into a root-only temporary directory;
2. reject absolute paths, `..`, links, or special archive members;
3. run SQLite `PRAGMA integrity_check` and `PRAGMA foreign_key_check` for all
   three databases;
4. require non-empty host/GPU and account/catalog state and zero active GPU
   claims, without a hardcoded host or GPU count;
5. validate the admin token length and copy the restored PKI/config;
6. start a second controller **only in an isolated temporary directory**, on
   ephemeral ports bound to `127.0.0.2`;
7. validate `/healthz` with the restored CA and fetch hosts through the
   restored bearer-authenticated admin API, requiring its host count to match
   the restored control database;
8. terminate the drill controller and remove the temporary plaintext tree.

The live drill on 2026-12-17 returned:

```json
{
  "active_claims": 0,
  "admin_api": "healthy",
  "backup_integrity": "ok",
  "restored_gpus": 20,
  "restored_hosts": 4,
  "sqlite_integrity": "ok"
}
```

Only after a successful drill does Rig 2 write the non-sensitive completion
summary and SHA-256 to `/var/lib/coresome/backup-status.json` on the VPS.
The VPS monitor marks missing/stale (>36 hours) or failed backups as a
failure.

## Recovery procedure

For a VPS loss:

1. provision a replacement only after repeating the production-service audit;
2. install the same approved Coresome release and systemd unit;
3. decrypt the latest verified archive on the replacement under mode 0700;
4. restore `control.db` to `/var/lib/coresome/control.db` with owner
   `coresome:coresome` and mode 0600;
5. generate a new server private key/certificate from the preserved CA; keep a
   new server SAN for the replacement address;
6. rotate the admin bearer token;
7. start the service with **no agents connected**, verify DB integrity and
   admin inventory, then expose only Tailscale Serve agent ingress;
8. move agents one at a time and verify each heartbeat/certificate before the
   next;
9. run a fresh backup and restore drill.

Agents retain local claims during an outage and never restart mining on
claimed GPUs. Never release a claim merely because the restored controller
does not recognize it; the existing local-claim quarantine and cleanup path
must reconcile it.

## Production rollback

The Rig 2 controller snapshot, code, configuration, CA and token remain
encrypted on Rig 2. Rollback requires stopping the VPS controller before
restoring/starting Rig 2, then reverting agents with their saved
`control-url-backup.json`. Starting both controllers is forbidden.

For accidental VPS-wide configuration changes, use the pre-change encrypted
production archive and Docker/systemd metadata as evidence. No production
container, database, certificate, or application file was modified during
Phase 2A, so normal rollback does not require restoring that archive.
