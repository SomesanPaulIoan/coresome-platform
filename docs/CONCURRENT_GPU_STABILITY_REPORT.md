# Concurrent GPU Stability Report

Date: 2026-12-23 UTC
Live 20-instance lifecycle result: **NOT EXECUTED — BLOCKED BY OWNER-GATED TEST FUNDING AND MFA**

No twenty-simultaneous customer-lifecycle test is represented as passed.

## Current live fleet baseline

Measured immediately after the Phase 6 wallet deployment:

| Invariant | Live result |
|---|---|
| Hosts online | 4/4 |
| GPUs installed and accounted for | 20/20 |
| Health diagnostics | 19 `ok`; 1 documented historical `Remapped Rows uncorrectable counter=2` warning on Rig 2, unchanged |
| Hardware-qualified GPUs | 20/20 |
| Sanitization classification | 20/20 `qualified_unsanitized` |
| Active instance allocations | 0 |
| GPU claims | 0 |
| Orphaned local claims | 0 |
| Independent active Pearl miners | 20/20 |
| Configured power limit | 20/20 at 320 W |
| Protected container identities | Unchanged |

Evidence: `docs/evidence/phase6/production-after-wallet-cutover.json`.

The fleet composition remains:

- Rig 1: 1 × RTX 4080 + 3 × RTX 4080 SUPER;
- Rig 2: 5 × RTX 4090;
- Rig 3: 6 × RTX 5080;
- Rig 4: 5 × RTX 5080.

## Verified in earlier real-hardware qualification

Phase 5 rebuilt, signed, attested, distributed and requalified all nine active
customer images across all four rigs. The evidence records **57/57 passed real
workload cases**, including exact CDI UUID visibility, CUDA/PyTorch, NCCL,
single and multi-GPU vLLM, ComfyUI image/video, Ollama, audio, LoRA/QLoRA
training and Jupyter fine-tuning.

Every case verified exact GPU visibility, provider-independent output or
inference, clean termination, preservation of unrelated miner container IDs
and 320 W limits. The run included:

- Rig 1 four-GPU mixed RTX 4080/4080 SUPER cases;
- Rig 2 four- and five-GPU RTX 4090 cases, including preservation of the
  fifth unallocated miner during a four-GPU allocation;
- Rig 3 same-NUMA two- through six-GPU cases;
- Rig 4 same-NUMA two- through five-GPU cases.

This is strong real-hardware workload qualification, but it is not a
twenty-simultaneous customer-lifecycle run. The number of passed cases is not
the number of simultaneous workloads.

Evidence:

- `docs/evidence/phase5_final/requalification/full-summary.json`
- `docs/evidence/phase5_final/final-production-state.json`
- `docs/TEMPLATE_QUALIFICATION_MATRIX.md`
- `docs/FLEET_QUALIFICATION_MATRIX.md`

## Automated and isolated database concurrency

The current PostgreSQL runtime suite passed **8/8** tests in a disposable
PostgreSQL 17 container. It includes:

- 70 concurrent scheduler allocations that produced 70 unique claims and zero
  duplicate GPU claims;
- capacity exhaustion handling with bounded rejection;
- concurrent financial ledger writes with exact final balance and append-only
  enforcement;
- fresh application of migrations through
  `postgres:008_phase6_invitations_promotions`;
- promotion uniqueness and append-only ledger constraints at the schema level.

Phase 5 also recorded a standalone 100-request / 32-worker PostgreSQL benchmark
with 70 synthetic GPUs and 70 successful unique claims. These are isolated
PostgreSQL scheduler/financial tests; they do not start real containers.

Evidence:

- `docs/evidence/phase6/postgresql-integration.json`
- `docs/evidence/phase5_final/postgres-70gpu-financial-benchmark.json`
- `docs/evidence/phase5/postgresql-70-gpu-concurrency.json`

## Why the real 20-instance test is blocked

The Phase 6 real wallet is now fail-closed:

- `funding_mode=real`;
- simulated top-ups are rejected;
- payment checkout is disabled pending fiscal/legal approval;
- no real ledger balance exists for an internal test account;
- owner MFA is not enrolled;
- creating an auditable real-credit adjustment or activating a production
  invitation campaign through the normal administration path requires MFA.

Creating an internal funding adjustment by bypassing MFA or directly editing a ledger would
weaken the financial controls this release is intended to preserve. It was not
done. The owner must therefore approve the exact internal test account funding
mechanism before the live test.

The current fleet also reports 17 standard-package rentable GPUs and a
three-GPU standard-package shortfall. A 20-instance run must deliberately use
the approved adaptive minimum CPU/RAM package for the capacity-balanced
remainder so that every instance receives at least 2 vCPU and 8 GiB RAM per
GPU. The scheduler must reject an overcommit rather than silently reduce an
existing guarantee.

## Approved 20-instance test plan

Before execution, the owner must approve and fund at least one dedicated
internal test account through an audited mechanism. Confirm there are no
external customer workloads.

Capture before the test:

- exact 20 GPU UUIDs, host mapping and topology;
- all 20 miner container names and IDs;
- power limits, temperatures, power draw and PCIe link state;
- zero claims, zero instances, zero orphan claims;
- current implementation and database/ledger reconciliation.

Then run:

1. Create 17 instances using the standard package.
2. Create the remaining 3 with the approved adaptive minimum resource package
   where the host capacity calculation allows.
3. Create requests concurrently and confirm unique claims, exact CDI UUIDs and
   no duplicate allocation.
4. Hold all 20 workloads through an extended stability interval while checking
   host health, CUDA/device-node visibility, sibling isolation, power limits
   and miner preservation for any temporarily unallocated GPU.
5. Perform concurrent Stop, Start, Restart and mixed lifecycle operations on
   independent accounts.
6. Exercise a multi-GPU allocation only after first terminating enough single
   GPU work to free a qualified same-host topology.
7. Submit deliberately overcommitted requests and confirm graceful rejection
   with no partial claims.
8. Record bot usage and financial ledger writes under concurrent lifecycle
   calls; check exact once-only charges.
9. Interrupt control-plane/agent network paths and verify fencing, recovery
   and no duplicate claim.
10. Stop all test compute, terminate all test instances and verify 20/20 miner
    restoration, zero claims, zero instances and unchanged non-target miner
    IDs.

Pass criteria:

- 20 exact unique GPU claims during the full run;
- zero duplicate or partial claims;
- zero exposure of an unrequested GPU;
- no sibling workload restart from another lifecycle action;
- unchanged miner IDs while their GPU remains unallocated;
- exact resource guarantees and no overcommit;
- zero duplicate financial entries and exact final balance;
- zero residual instances or claims after cleanup;
- 20/20 accounted, commercially qualified GPUs and independent miners at 320 W
  after cleanup, with any documented hardware warning unchanged;
- no kernel/driver errors or host boot/driver changes.

The result remains **BLOCKED — OWNER ACTION REQUIRED** until this run is
executed and its sanitized evidence is checked in.
