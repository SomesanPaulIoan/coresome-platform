# Coresome Documentation Style Guide

Coresome documentation explains how the current service works and how customers can complete real tasks. The writing standard is consistent with product engineering documentation: accurate, direct, specific and transparent about limits.

## Voice and structure

- Write in professional technical English for an international audience.
- Lead with what the reader can accomplish and what will happen. Avoid marketing language and repeated introductions.
- Use imperative steps for procedures and present tense for behavior.
- Define a term the first time it appears and then use the same term consistently.
- Prefer short paragraphs, active voice and concrete verbs.
- Explain a requirement before a step depends on it.
- State what a control does and what it does not isolate or guarantee.

Use “instance” for a customer deployment, “workspace” for encrypted `/workspace`, “GPU allocation” for the exact reserved devices, and “physical host” for hardware shared by multiple allocations. Do not call an instance a VM, dedicated physical server or hardened sandbox.

## Accuracy rules

- Document only behavior present in the current release and verified against code, configuration or recorded evidence.
- Never invent a benchmark, range, uptime percentage, response time, support commitment, security certification, legal approval or accounting approval.
- Label a measured result with its GPU, runtime, model revision, precision, batch/concurrency, input dimensions and date where relevant.
- Keep “measured,” “estimate,” “projection” and “hardware specification” distinct.
- Do not describe Docker/NVIDIA CDI as hardware-isolated tenancy or claim verified GPU memory sanitization.
- Do not present a catalog entry as deployable unless the live configuration is qualified.

## Public and private boundary

The public portal includes guidance for customers, approved public read APIs, security boundaries and support. It must not include:

- host addresses, private network names, GPU UUIDs, internal management ports or administrative commands;
- credentials, secret names that reveal a workable attack path, private provider URLs or session values;
- internal phase labels, policy identifiers, reconciliation state identifiers or launch-gate implementation terms;
- customer names, emails, billing data, invoice content or workspace files;
- retired funding language or descriptions of synthetic funding as a production feature.

Internal architecture, deployment, incident and recovery details belong under `docs/internal/`, linked runbooks or other repository-only locations. Private does not mean “may contain secrets”; secrets still remain outside Git.

## Source-derived facts

Prices, GPU availability, model configurations and template compatibility change from data sources. Publish them through a live directive or derive them from the backend:

- `:::pricing-table` renders the public pricing endpoint.
- `:::pricing-calculator` calculates an estimate from that endpoint.
- `:::model-catalog` renders the qualified model endpoint.
- `:::architecture-diagram` explains the stable component boundary.
- `:::platform-status` renders non-sensitive aggregate availability.

Do not copy a current numeric price into prose when the page can render the authoritative value. A worked example can use symbolic arithmetic or the interactive calculator.

## Code and commands

- Commands must be runnable in the documented environment or clearly marked as an illustrative value to replace.
- Use `~~~bash`, `~~~python`, `~~~json` or `~~~javascript` fenced blocks. The documentation build syntax-checks common executable examples where practical.
- Never include a secret in an example, including a realistic provider token or private key.
- Show the smallest command that proves the intended behavior, then explain its expected result.
- Prefer `127.0.0.1` only when it is inside the customer container and the surrounding sentence makes that scope explicit.

## Callouts and components

Use the smallest component that adds meaning:

```text
:::note Scope or clarification
Text.
:::end

:::tip Useful practice
Text.
:::end

:::warning Risk or irreversible action
Text.
:::end
```

Reserve warning callouts for a genuine consequence such as irreversible deletion, payment duplication or crossing a security boundary. Do not turn every paragraph into a warning.

Language tabs are useful when the same read request is shown in cURL, Python and JavaScript. Avoid tabs for different procedures that a reader might need to compare side by side.

## Images and diagrams

- Use screenshots only when they teach a location, state or workflow that prose cannot explain as well.
- Crop to the relevant interface and use synthetic or public data. Never include a real customer email, billing address, invoice, token, session or private infrastructure name.
- Prefer an original diagram for architecture, lifecycle, topology or trust boundaries.
- Keep image text large enough for mobile display and supply a meaningful filename and alternative text.
- Record the source route and capture date when refreshing screenshots. Remove outdated images rather than keeping an “old screenshot” alongside the current one.

## Legal and fiscal content

Explain the customer-visible currency, tax presentation and invoice state using plain language. Do not claim an accounting approval, international VAT treatment or e-Factura outcome without the approved record. Refer to the binding policy pages for legal terms and do not silently rewrite those terms as marketing copy.

## Terminology

| Prefer | Avoid |
| --- | --- |
| GPU allocation / dedicated GPU | dedicated server, guaranteed host |
| physical host | “the rig” in public content |
| workspace | disk, drive, cloud drive |
| pending usage | vague “processing charge” |
| available credit | “spendable balance” without explaining sources |
| invoice PDF is preparing | “PDF failed” before the retry policy completes |
| provider payment verification | “successful redirect” |
| independent security review | “audited” without naming the reviewer |

The public [technical glossary](/docs/glossary) uses these terms in customer-facing definitions. Keep both lists aligned.
