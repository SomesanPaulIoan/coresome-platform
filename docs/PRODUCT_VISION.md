# Coresome Product Vision

## Purpose

Coresome is a European GPU Cloud platform for international customers, with
its official public domain at `coresome.eu`.
It starts with four self-operated Linux GPU rigs and a small, deterministic
orchestrator. The same control and host interfaces are intended to support
external providers, additional locations, and thousands of physical hosts
without changing the customer-facing lifecycle.

The initial commercial product is GPU compute backed by local host resources.
The platform will grow into adjacent compute and storage services only after
the allocation, isolation, accounting, and recovery foundations are reliable.

## Product sequence

1. **GPU Compute**: on-demand 1–6 GPU instances, local ephemeral storage,
   SSH/SCP/SFTP access, scheduler-backed configuration, and qualified
   templates. Custom images remain disabled until safe ingestion and
   qualification exist.
2. **Mining fallback**: healthy unallocated GPUs run Pearl mining so idle
   capacity has a measurable baseline. Customer workloads always take
   precedence over mining on the GPUs they reserve.
3. **Local storage lifecycle**: each instance receives dedicated encrypted local
   storage with a hard capacity limit. Storage is ephemeral and exists for the
   lifetime of that instance.
4. **Commercial storage**: persistent network volumes, NAS, S3-compatible object
   storage, distributed storage, and storage subscriptions.
5. **Higher-level workloads**: cloud editing, rendering, AI training and
   inference, and GPU marketplace offerings.

## Product principles

- **Stable identity**: GPUs are identified by NVIDIA UUID, never by a mutable
  device index.
- **Independent placement**: every physical GPU can be reserved, released, and
  monitored independently. Multi-GPU instances are formed only from explicitly
  reserved UUIDs on one host.
- **No accidental interruption**: provisioning or terminating one instance
  must not restart unrelated workloads, Docker, the NVIDIA driver, or the
  host.
- **Honest capacity**: physical free space, committed reservations, actual
  customer use, infrastructure reserve, and uncommitted commercial capacity
  are separate measurements.
- **Reversible automation**: every control-plane command is idempotent and
  fenced to one allocation. Failure paths either compensate or preserve a
  recoverable local record.
- **Trusted internal first**: Phase 1 is an internal test platform. Public
  multi-tenant workloads require VM or equivalent isolation before launch.

## Near-term customer promise

A customer selects a GPU model and quantity, a qualified image, and any
additional local ephemeral storage beyond the included package, then supplies
an instance name, optional non-secret environment, and an SSH public key.
Coresome derives a capacity-aware allocation automatically, targeting up to 8
vCPU, system RAM equal to nominal GPU VRAM, and 20 GiB of local encrypted SSD
per rented GPU. It atomically reserves those resources on one physical host,
stops mining only on the selected GPU UUIDs, provisions the workload and
storage, and returns private SSH details. Stop preserves the encrypted files
on their original host while releasing GPU and compute resources; only the
entire reserved SSD remains billed. Start revalidates and reacquires a
compatible configuration on that host. Permanent termination destroys the
storage and returns released GPUs to mining independently.

Customers are explicitly told that local instance storage is ephemeral. It
does not survive permanent termination or physical storage failure, and it is
not a backup service.

## Phase 2B customer experience

The first complete commercial surface is private and invitation-only. It
connects an authenticated customer application to the existing authoritative
scheduler rather than creating a second orchestration path.

An approved internal customer can create an account, inspect real same-host
GPU offers, choose a GPU quantity and total local SSD capacity within the
scheduler limit, select an internally qualified template, manage SSH public
keys, review an itemized backend quote, deploy a real instance, connect over
the private path, monitor scoped telemetry, stop/start/restart or terminate it,
and review usage with paid and promotional service-credit billing.

CPU and RAM are not separate customer choices. The standard package is derived
from versioned configuration and shown as included in the GPU price. Host
capacity is reduced when a rig cannot guarantee that package for every
hardware-qualified GPU concurrently, without lowering safety reserves.

The product continuously distinguishes hardware-qualified capacity, currently
available capacity, reserved/rented capacity, and internal-only hardware. The
marketing interface states that public launch remains blocked by the security,
isolation, sanitization, supply-chain, backup, alerting, and billing gates.
