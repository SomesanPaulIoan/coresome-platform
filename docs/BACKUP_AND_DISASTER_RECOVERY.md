# Backup and Disaster Recovery

## Scope

Coresome backs up the platform service plane: control, commercial and gateway databases plus required non-secret configuration. It does not back up customer workspaces, arbitrary host data or decrypted credentials.

Recovery of the platform is separate from recovery of a customer instance. A local GPU-host disk failure can destroy that instance's encrypted workspace.

## Backup set

An encrypted archive contains:

- custom-format dumps of the control, commercial and gateway PostgreSQL databases;
- required configuration for the scheduler, commercial service, gateway and public SSH broker;
- control-plane PKI and encrypted service connection files;
- database and archive SHA-256 manifest;
- schema and migration metadata needed for restore verification.

Credentials may be required to start the restored services, so they exist only inside the encrypted archive and protected service configuration. They never appear in Git, reports or logs.

## Encryption and off-host execution

A backup host outside the primary service-host failure domain streams a consistent archive and encrypts it before retention. The encryption key is stored separately from the archive and outside Git and the primary service host.

The process:

1. verifies required database and configuration inputs;
2. creates database dumps using consistent PostgreSQL export;
3. records hashes in a bounded manifest;
4. encrypts the archive outside the primary service host;
5. verifies completion before replacing the last known-good archive;
6. copies only ciphertext and checksum to a second host.

A partial or failed archive never overwrites the last verified copy.

## Restore verification

A backup is usable only after:

- archive checksum verification;
- decryption in an isolated temporary recovery environment;
- integrity validation of all three databases;
- schema and migration verification;
- row-count and key-index checks against the manifest;
- controller startup against the restored database;
- ledger and balance-chain reconciliation;
- protected-service and secret-hygiene checks;
- matching ciphertext digest on the second replica.

The restored controller runs with agents disconnected until consistency is proved. Two write-capable schedulers are never started against the same fleet.

## Recovery procedure

1. Declare the service failure and preserve the last known-good archive and second replica.
2. Establish the exact recovery point and whether the primary host is recoverable.
3. Verify the archive checksum without changing the original.
4. Decrypt and restore in an isolated environment using the separately held key.
5. Start PostgreSQL and the scheduler with no agent command acceptance.
6. Verify counts, claims, fences, pricing snapshots, balances, invoices and ledger chain.
7. Reconcile any gap between the recovery point and observed provider/usage state.
8. Reconnect agents one at a time, preserving local claims and mining state.
9. Verify public and protected services, launch/access invariants and the final fleet state.
10. Record recovery point, reconciliation, gaps and follow-up actions.

Customer workspaces are not reconstructed. An instance whose local host/disk failed remains unavailable.

## Failure scenarios

| Failure | Recovery behavior |
| --- | --- |
| Controller process failure | systemd restart; agents retain local claims and reconnect idempotently |
| Primary service-host loss | Recover on replacement infrastructure from the latest verified backup; service is unavailable until operator action |
| PostgreSQL corruption | Restore all three databases into an isolated service and reconcile the recovery gap |
| Primary backup corruption | Reject it, retain the last known-good copy and use the second ciphertext replica |
| GPU-host loss | Host and its local instances go offline; no cross-host workspace recovery is claimed |
| Backup-key loss | Archives cannot be restored; key recovery and custody are separate controls |
| Commands uncertain during outage | Hosts keep fences; no timeout releases resources |

## Current validation

The 2026-12-25 encrypted backup passed archive integrity, checksum verification, isolated restore of all three PostgreSQL databases, restored-controller startup, ledger validation and second-replica ciphertext comparison. See [backup verification evidence](evidence/phase14/backup-verification.json).

## Current limits

- One primary service host and one PostgreSQL deployment remain a shared failure domain.
- Restore requires operator coordination; automatic failover is not implemented.
- Recovery objectives and offsite retention must be approved for the intended commercial availability scope.
- Backup encryption protects platform data, not workspace contents.
- A backup does not prove GPU hardware sanitization or replace application consistency testing.

See [ARCHITECTURE.md](ARCHITECTURE.md), [HIGH_AVAILABILITY_ARCHITECTURE.md](HIGH_AVAILABILITY_ARCHITECTURE.md) and [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md).
