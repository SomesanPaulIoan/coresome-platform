# Coresome.ai Product Vision

## Purpose

Coresome.ai is a distributed GPU cloud platform for international customers.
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

A customer selects a GPU count, CPU, memory, local ephemeral storage, image,
environment variables, and SSH public key. Coresome atomically reserves all
resources on one physical host, stops mining only on the selected GPU UUIDs,
provisions an isolated container and storage volume, and returns SSH details.
Stop/start preserves the instance data. Permanent termination destroys the
storage and returns the GPUs to mining independently.

Customers are explicitly told that local instance storage is ephemeral. It
does not survive permanent termination or physical storage failure, and it is
not a backup service.

## Phase 2B customer experience

The first complete commercial surface is private and invitation-only. It
connects an authenticated customer application to the existing authoritative
scheduler rather than creating a second orchestration path.

An approved internal customer can create an account, inspect real same-host
GPU offers, configure scheduler-bounded CPU/RAM/SSD resources, select an
internally qualified template, manage SSH public keys, deploy a real instance,
connect over the private path, monitor scoped telemetry, stop/start/restart or
terminate it, and review usage with clearly labeled simulated test billing.

The product continuously distinguishes hardware-qualified capacity, currently
available capacity, reserved/rented capacity, and internal-only hardware. The
marketing interface states that public launch remains blocked by the security,
isolation, sanitization, supply-chain, backup, alerting, and billing gates.
