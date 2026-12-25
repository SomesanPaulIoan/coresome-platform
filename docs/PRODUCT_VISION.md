# Coresome Product Vision

## Purpose

Coresome is an owner-operated GPU cloud platform for AI development, model evaluation, inference, generation, transcription and fine-tuning. The product makes dedicated physical GPU compute accessible with predictable pricing, transparent technical boundaries and a developer workflow that does not require customers to operate a host.

The platform is built from directly controlled resources and simple, deterministic orchestration. It does not resell anonymous marketplace capacity or hide the physical nature of the service behind an abstract compute tier.

## Product principles

- **Physical identity:** every GPU is allocated by stable NVIDIA UUID.
- **One authority:** the scheduler commits capacity and cannot be bypassed by the UI or price estimate.
- **Independent lifecycle:** one workload can start, stop or terminate without disturbing another GPU or container.
- **Local encrypted storage:** customer files stay with the GPU host that provides the instance.
- **Measured qualification:** hardware, model, image and topology claims require exact-scope evidence.
- **Transparent cost:** one pricing engine produces quotes and captures immutable snapshots.
- **Operational restraint:** failures leave resources fenced rather than silently reallocated.
- **Direct economics:** efficient use of owned hardware supports accessible prices and sustainable growth.
- **Documented boundaries:** customers see the shared-kernel, driver and storage limitations before choosing a workload.

## Present capabilities

The current platform provides:

- owned GPU compute across four Linux hosts and 20 NVIDIA GPUs;
- single-GPU and qualified same-host multi-GPU instances;
- exact CDI allocation, hardened containers and resource limits;
- encrypted local workspaces;
- Web Terminal, File Manager, JupyterLab and guided AI applications;
- public SSH, SCP and SFTP;
- qualified Ubuntu/CUDA, PyTorch, vLLM, Ollama, ComfyUI, transcription and fine-tuning images;
- independent per-GPU mining for idle capacity;
- verified paid credits, promotional grants, Revolut checkout, SmartBill invoicing and exact ledger accounting;
- account, support, administrative MFA, monitoring and encrypted backup controls.

Access is invitation-based and approval-gated. Internal production acceptance is complete, while independent security assessment and explicit residual-risk acceptance remain necessary before unrestricted multi-tenant availability.

## Customer promise

For each accepted and READY deployment, Coresome aims to provide:

1. the exact qualified GPU configuration shown in the accepted quote;
2. a documented runtime, image and resource package;
3. isolated account access and no access from another customer account;
4. deterministic Stop, Start, Restart and Terminate behavior;
5. clear distinction between running compute, retained storage and destroyed data;
6. lifecycle and billing records derived from the backend rather than browser guesses;
7. a support path that never requires disclosure of passwords, private keys or card data.

The promise does not include dedicated physical hosts, VM-level isolation, hardware GPU memory sanitization, customer-workspace backup, continuous availability or a service-level guarantee.

## Future direction

Growth is driven by measured capacity and operational maturity.

### Fleet expansion

Additional hosts enter through the same host onboarding, inventory, qualification, reservation, monitoring and mining-preservation model. A larger distributed fleet should support multiple locations without creating a second scheduler or changing customer lifecycle semantics.

### Redundant service plane

Before claiming higher availability, the platform needs redundant application services, independent database failure domains, tested failover and independent monitoring. Replication is an infrastructure decision, not a UI feature.

### Dedicated data plane

Large model, dataset and output transfers should move to an authenticated data service when measured demand exceeds the shared control host. The data path must remain deployment-bound, short-lived, quota-aware and unable to select arbitrary destinations.

### Customer automation

A customer API, API keys, CLI, SDK and webhooks require a dedicated authorization model with narrow scopes, revocation, audit and rate limits. Their existence is not implied by the read-only public catalog API.

### Persistent and shared services

Network storage, object services, managed deployment endpoints, multi-node training and external provider participation are potential future products. Each requires its own security, lifecycle, accounting and recovery contract before activation.

## What will not change

- Exact GPU identity and atomic allocation.
- Per-GPU mining and lifecycle independence.
- Physical ownership and transparent infrastructure economics.
- Fail-closed security and qualification.
- Data-locality rules for current compute instances.
- Honest disclosure of shared-kernel and sanitization limits.
- Documentation driven by implementation and measured evidence.
