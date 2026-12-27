# Phase 24 engineering handoff

Phase 24 can begin after review of the functional closure and remaining activation gates. This handoff reflects the Founding Beta product and existing workflows. [Phase 22.2 creative closure](PHASE_22_2_FINAL_CREATIVE_CLOSURE.md) · [Phase 23.2 inference and training closure](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md) · [Requirements matrix](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md)

## Commercial activation status

- Creator Studio voice-over is active on new Wan 2.2 TI2V 5B rentals with one RTX 4090 at $0.35/hour. The signed runtime offers five presets on the rental's CPU. Hosted checks covered previews, speaking rate and regeneration, mixed audio, timed captions, SRT/VTT and decoded MP4. All five qualified Creator Studio video configurations retain their included CPU storyboard. [Signed voice offer](evidence/commercial-activation/voice-catalog-release.json) · [Hosted verification](evidence/commercial-activation/voice-production.json) · [Voice provenance and licenses](../containers/creator-narration/NOTICES.md)
- The inference acceptance release supports an explicit account allowlist. Production customer access remains disabled pending funded, isolated Founding Beta accounts and the authenticated two-account flow. Both guided Training Studio profiles remain commercially listed. Playground history remains active on its qualified Blackwell placement. Authenticated Training Studio and Playground acceptance also needs funded test accounts. [Customer acceptance prerequisites](evidence/commercial-activation/customer-acceptance-prerequisites.json) · [Live catalog preflight](evidence/commercial-activation/public-preflight.json)

## Architecture and ownership

- The React and TypeScript commercial frontend calls the commercial API through its same-origin session and CSRF contract. The commercial service owns customer identity, account approval, MFA, offers, quote signatures, credit, ledger, invoices, support and deployment metadata in PostgreSQL.
- The separate control plane owns placement, reservations, immutable allocation and quote constraints, attempts and commands. An offer summarizes config and live capacity. Only the scheduler transaction assigns GPUs, CPU, RAM, local encrypted SSD and the SSH port.
- The rig agent owns the workload runtime, exact CDI UUID device injection, pinned images and read-only model artifacts. One mining container runs independently per unallocated GPU. Compute reservation, Stop, Start and termination reconcile mining per allocated UUID.
- The workspace gateway owns short-lived workspace authorization, transfers and streaming. It uses deployment-scoped, pinned-host-key SSH credentials with fixed commands. Jupyter has a separate browser origin. Browser tools use the existing rental and its retained encrypted workspace.
- Catalog configurations record qualification constraints and performance measurements. The API calculates pricing and included resources. Frontend components render these values. Candidate inference uses a separate instance-key path through the same narrow gateway and retains the current GPU-hour billing contract. [Architecture](../ARCHITECTURE.md) · [Security](../SECURITY.md)

## Customer-facing routes

| Surface | Routes |
| --- | --- |
| Marketing and status | `/`, `/gpus`, `/apps`, `/pricing`, `/about`, `/faq`, `/contact`, `/status` |
| Model-first workflow | `/apps/<category>`, `/apps/<category>/<model>`, `/apps/deploy` with the selected model and qualified configuration |
| Hardware-first workflow | `/gpus`, `/deploy` |
| Documentation | `/docs`, `/docs/<slug>` including Model Catalog, Compute Benchmarks, vLLM, Creator Studio Projects and Training Datasets; `/sitemap.xml` |
| Authentication | `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` |
| Account | `/dashboard`, `/dashboard/instances`, `/dashboard/instances/<id>`, `/dashboard/billing`, `/dashboard/ssh-keys`, `/dashboard/security`, `/dashboard/legal`, `/dashboard/support`, `/dashboard/support/<ticket>` |
| Legal and consumer | `/legal`, `/legal-center`, `/legal/<en\|ro>/<slug>`, `/terms`, `/privacy`, `/acceptable-use`, `/payment-credit-policy`, `/refund-policy`, `/storage-retention-policy`, `/security-shared-responsibility`, `/withdraw` |
| Authorized workspace origins | `/connect#<one-time-code>`, `/w/<deployment>/terminal`, `/w/<deployment>/files`, `/workspace/<opaque-id>/` for Jupyter and managed apps; Tool actions are created from the owned instance detail |
| Restricted administrator | `/admin`, `/admin/legal-operations` with existing MFA and step-up |
| Managed inference release candidate | Instance detail **API Access**, `/inference/<deployment-id>/v1/models`, `/inference/<deployment-id>/v1/chat/completions`. Keep gated until approved acceptance. |

Production route families are defined in [App.tsx](../web/src/App.tsx), the [commercial API server](../commercial/server.py) and the [workspace gateway](../gateway/server.py).

## Journeys to preserve

- An invited customer registers, verifies email, accepts current legal documents and signs in. Account, balance, checkout, invoice download and email, and support stay within the approved account. Administrator writes retain MFA step-up and audit records.
- Apps opens with a model selection. The customer compares every qualified CPU/RAM/SSD and GPU alternative, sees unavailable capacity and measured limits, reviews a signed quote and deploys. GPU Cloud remains the hardware-first entry. Handle policy and availability changes with an updated signed quote and explicit confirmation.
- READY opens Terminal, Files, Jupyter or the appropriate managed app. Transition states remain authoritative. Stop preserves encrypted files and follows the deployment’s pricing snapshot. Start restores the same customer-owned workspace. Permanent termination requires confirmation and destroys the workspace and workload host key.
- Creator Studio uses project versions, an editable timeline, queued scenes, references, native canvas caps, camera and continuation controls, captions, audio editing and MP4/ambient export. The local storyboard provider is part of new exact Creator Studio video configurations. Show supported presets from the runtime contract and represent 4K or 60 fps as post-processing where applicable.
- Guided Training Studio uses exact Qwen3 0.6B LoRA/QLoRA configurations, datasets inside the owned workspace, training progress, checkpoint recovery and adapter export. Advanced terminal guide covers larger qualified scopes. Keep dataset ownership, retained artifacts and the distinction between guided and terminal modes.
- Playground uses the configured managed model and streams sanitized output in an authorized workspace. Preserve history and input focus, and make unsupported controls unavailable for the deployment. Candidate API Access has one-time key display, copy affordances, usage and revocation without changing billing or the rental lifecycle.

## Design system and touchpoints

The existing dashboard uses CSS variables for light/dark themes, shared React components, Lucide icons and local Inter, Plus Jakarta Sans and IBM Plex Mono assets. Keep semantic buttons, accessible labels, visible focus, contrast and touch targets. The managed workspace has its own HTML, CSS and JavaScript surface, with a separate asset build from the commercial dashboard. [AppShell](../web/src/AppShell.tsx) · [Shared components](../web/src/components.tsx) · [Global styles](../web/src/styles.css) · [Apps pages](../web/src/AppsPages.tsx) · [Instance management](../web/src/InstancePage.tsx) · [Managed application shell](../gateway/static/application.html)

Current friction includes dense configuration comparisons, a second visual system in managed workspaces, long narrow-screen timeline interactions, inconsistent first-run discovery between workspace tools, and advanced options mixed with frequent actions. Maintain one canonical state source per page. Confirm mobile focus, scroll and file transfer behavior with actual devices. Preserve copy, keyboard reorder, video preview, and focus during polling. Keep setup failures actionable and include exact compatibility and capacity causes.

## Regression anchors

- Backend suite covers commercial auth, MFA and sessions, financial ledger, payments and invoices, billing, lifecycle, security profile, storage and all scheduler ownership invariants. Isolated PostgreSQL exercises migration and concurrent claims. [Backend tests](../tests)
- Production Apps quote checks cover exact qualification and public response privacy. Local Playwright fixtures cover deployment transitions, Creator Studio, Training Studio and candidate API Access. Their test results distinguish fixture routes, current production browser checks and physical hardware. [Browser suites](../web/e2e)
- Keep docs search and sitemap in the build. Preserve all supported public docs and legal slugs, API contracts, accepted quote signatures and workspace connect fragments. [Documentation index](DOCUMENTATION_INDEX.md)
- GPU tenancy, signed image enforcement, host-key pinning, cross-account denials, MFA, fenced storage and GPU allocation, private service routes, and existing financial/legal policies are redesign constraints.
