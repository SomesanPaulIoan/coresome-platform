# Deployment experience and real-time lifecycle report

## Outcome

The customer GPU deployment wizard and instance management experience were
redesigned, implemented, validated, committed, and deployed to
`https://coresome.eu` on 25 December 2026.

Production release:
`/opt/coresome-commercial/releases/phase16-deployment-experience-20261225T204610Z-final`.
Rollback to the last complete commercial feature release before this work is
`/opt/coresome-commercial/releases/invitation-reissue-e4a56d9-20261225T2042Z`.

`origin/main` advanced during implementation with registration approval and
audited invitation reissue. The final release was rebuilt after rebasing those
commits, preserves that functionality, and replaced the initial Phase 16
archive before final verification. No customer or financial data changed
during either switch.

The deployment restarted only `coresome-commercial.service`. It did not restart
Docker, PostgreSQL, Tailscale, the control plane, a GPU rig, customer
containers, mining containers, or unrelated websites.

## Root causes found and fixed

1. **Compatibility was coupled to current capacity.** The template evaluator
   filtered GPUs by currently rentable capacity before checking image, driver,
   topology, GPU count and model evidence. A full host therefore caused a
   qualified configuration to disappear or appear permanently unavailable.
   Structural compatibility now uses all commercially qualified host devices,
   while availability is evaluated separately from live capacity.
2. **Exact evidence was discarded during capacity exhaustion.** The model-first
   path skipped an offer whenever it was not deployable and discarded model
   configurations when no GPU was free. Exact persisted configurations now
   remain visible with `temporarily_unavailable` status and an explanation.
3. **Stale catalog metadata overrode exact model evidence.** A model-level
   `pending` marker could leave an exact qualified model configuration pending
   forever. Exact qualified configuration evidence now determines the public
   compatibility state. Workloads without exact evidence remain explicitly
   not yet qualified.
4. **Lifecycle discovery ran only on a 15-second timer.** The commercial
   service now reconciles transitional instances on a one-second cadence,
   publishes only after durable persistence, and fans committed events to
   authenticated SSE clients. Billing and slow reconciliation remain on their
   existing lower-frequency cadence.

## Compatibility matrix

The live audit compared the public offers, model catalog, template catalog and
per-model compatibility endpoint. It found 4 offers, 62 exact qualified model
configurations, 26 catalog models, 20 currently deployable model entries, and
no contradiction between qualified configurations and template eligibility.

The live 1-, 2- and 4-GPU matrix is summarized below. Entries count compatible
models with exact persisted configuration evidence; they are not inferred from
aggregate VRAM.

| GPU family and fleet location | 1 GPU | 2 GPUs | 4 GPUs |
| --- | ---: | ---: | ---: |
| RTX 4090, Bistrița | 9 models | 3 models | 1 model (Qwen 2.5 72B AWQ, TP4/PP4) |
| RTX 5080, Bistrița | 8 models | 2 models | 1 model (Qwen3 14B AWQ, DP4) |
| RTX 5080, Năsăud | 10 models | 1 model | Not yet qualified |
| RTX 4080, Bistrița | 7 models | Not yet qualified | Not yet qualified |
| RTX 4080 SUPER, Bistrița | 9 models | 3 models | Not yet qualified |

Per-model explanations distinguish available, compatible but temporarily out of
capacity, incompatible per-device memory or count, and not yet qualified. For
example, the catalog reports that Qwen3 14B AWQ requires at least 8 GB per GPU
and keeps unmeasured counts disabled with the exact reason. It never treats
aggregate multi-GPU VRAM as a unified CUDA allocation.

Evidence: [`live-compatibility.json`](evidence/phase16/live-compatibility.json).

## GPU selection experience

Step 3 now presents compact GPU cards with the model name, location, selected
count, VRAM per device, total selected VRAM, vCPU/RAM, included encrypted SSD,
GPU hourly price, total instance hourly price, availability and parallelism.
GPU counts use a segmented control. Incompatible and not-yet-qualified counts
remain visible in a disclosure with reasons and available alternatives.

Technical performance and runtime evidence moved into a collapsed disclosure.
The same hierarchy is used in the GPU-first offer cards. The implementation was
checked in light and dark themes at 1440 px and 390 px with no horizontal
overflow.

## Automatic instance naming

The final deployment step now requests a real `template-N` name from the
backend. The input is populated with the returned value and remains editable.
The customer can deploy without editing it.

`instance_name_sequences` allocates suffixes atomically per account and base
name. `instance_name_reservations` prevents a token from being reused and
scopes consumption to its owning account. The suffix sequence is retained
across terminated instances. Custom names accept any printable value up to
80 characters. Immutable deployment IDs remain the authorization identity.

## Real-time lifecycle updates

`GET /api/v1/instances/events` is an authenticated Server-Sent Events stream.
Each connection receives an authoritative instance snapshot before advisory
events. Events contain only the deployment ID, status, safe status text and
timestamps; clients fetch the complete owner-scoped deployment after an event.

- per-account and total stream limits protect the one-vCPU VPS;
- each subscriber has a bounded 128-event queue;
- durable deployment event IDs provide ordering and duplicate suppression;
- EventSource reconnects automatically and obtains a fresh authoritative
  snapshot;
- while the stream is unavailable, transitional instances poll every 2.5
  seconds and stable instances poll every 12 seconds;
- focus, visibility and reconnect events trigger immediate resynchronization;
- navigation closes the stream and releases its server slot.

When the backend commits `READY`, the instance list and detail page update the
status, SSH/connection details, workspace and application actions, billing
state and lifecycle actions without a refresh. Failures use sanitized,
customer-facing explanations.

## Provisioning UX

The progress list uses confirmed backend stages: reserve GPU resources, prepare
the environment, start the instance, connect the workspace, and instance ready.
It does not invent percentages or completion estimates. A concise success
notice appears when readiness arrives; provisioning remains unbilled until the
confirmed readiness boundary.

## Validation

| Check | Result |
| --- | --- |
| Python regression suite | 545 passed, 13 PostgreSQL-only cases skipped in the base run |
| Isolated PostgreSQL 17 runtime | 13 passed, including the new migration |
| TypeScript and production builds | Passed; existing large-chunk advisory remains |
| Documentation validation | 38 articles, 300 headed sections, 78 sitemap URLs passed |
| Browser suite | 11 checks passed across desktop/mobile and light/dark |
| Lifecycle event propagation | 19 ms in the automated browser harness |
| Transitional polling fallback | Observed at 2.5-second intervals |
| Stable polling fallback | Observed at 12-second intervals |
| Live compatibility audit | Passed with zero contradictions |
| Served frontend identity | JS and CSS matched the local production build byte-for-byte |

Evidence: [`test-summary.json`](evidence/phase16/test-summary.json),
[`browser.json`](evidence/phase16/browser.json), and
[`frontend-bundle.json`](evidence/phase16/frontend-bundle.json).

The browser screenshots in `screenshots/phase16/` use isolated, sanitized
fixtures against the production frontend bundle. No customer account, customer
data, paid workload, or customer credit was used to produce them.

## Production preservation and backup

A fresh encrypted all-service backup was created outside Git and on the second
offsite replica before deployment:
`control-plane-20261225T203449Z.tar.gz.gpg`.

- SHA-256: `5332c699cdb032d97da4332a4176a8a788a5a7f9957686054d932e206e57b101`
- archive integrity: `ok`
- restore drill: `ok`
- second replica checksum: verified
- active claims at capture: `0`

Evidence: [`backup-verification.json`](evidence/phase16/backup-verification.json).

Before and after deployment:

- 4/4 hosts online and 20/20 GPUs mining;
- zero GPU claims and zero active customer instances;
- the same protected container IDs
  `27f3c9f251b1`, `331dcc667b24`, `66e392389e1f`, `d9ae6154d8f2`;
- identical invitation, payment, webhook, promotional grant, invoice, invoice
  collection, purchased-credit and promotional-credit state;
- payment, invoicing and transactional email remained enabled;
- `coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` returned HTTP 200;
- unauthenticated SSE and automatic-name requests returned HTTP 401.

Evidence: [`deployment.json`](evidence/phase16/deployment.json).

## Remaining limitations

- No live paid or customer GPU workload was started because no customer
  authorization was provided and credits may not be consumed. Live lifecycle
  correctness is covered by backend tests and the isolated browser/SSE harness.
- The live public model catalog took 0.8–1.6 seconds and an individual
  compatibility matrix 1.4–3.3 seconds in the final live audit on the one-vCPU
  VPS. The already-loaded catalog keeps model and GPU selection responsive
  while the explanatory matrix request runs; a short server-side catalog cache
  or a precomputed matrix is the next performance improvement if traffic grows.
- Screenshots use sanitized fixtures because customer data must not be exposed.
- Independent security review, verified hardware sanitization and the existing
  shared-kernel/NVIDIA launch gates remain unchanged and are not represented as
  closed by this release.
