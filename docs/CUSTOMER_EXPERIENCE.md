# Coresome Customer Experience

Phase 3A preserves the OpenAI-created Coresome visual identity: the original
logo assets, blue/black/white palette, geometric display typography, homepage
illustration, minimalist surfaces, and light/dark themes. New interfaces use
the existing tokens and shared components.

## Public information architecture

The homepage keeps the `GPU compute. On demand.` hero and presents information
in this order:

1. Hero and primary discovery action.
2. Live GPU availability.
3. How Coresome works.
4. Qualified AI environments.
5. Browser workspace demonstration using an actual Coresome File Manager image.
6. Infrastructure overview with live host, GPU, and SSD measurements.
7. Frequently asked questions.
8. Final GPU Cloud and sign-in actions.
9. Footer.

Live values come from `/api/v1/public/offers`, `/api/v1/public/status`, and
`/api/v1/public/templates`. No uptime, capacity, benchmark, customer count, or
geographic claim is fabricated.

Coresome is presented as an owned GPU cloud. Customer-facing navigation uses
**GPU Cloud**, not a third-party hardware marketplace.

## Physical locations

The commercial data model separates physical locations from host identities:

- `infrastructure_locations` stores customer-safe location IDs and display
  names.
- `host_locations` maps private host IDs to those locations.
- Rigs 1, 2, and 3 map to **Bistrița, Romania**.
- Rig 4 maps to **Năsăud, Romania**.

Customer APIs expose location IDs and city/country names. They do not expose
private addresses, network details, or host IDs. Existing reservations,
pricing snapshots, GPU UUIDs, and scheduler topology remain attached to host
and allocation records and are unchanged by location presentation.

## Authenticated application shell

Protected customer routes use a compact application header and collapsible
sidebar. The navigation is grouped as Compute, Account, and Help. The marketing
header and footer are removed from protected pages. Signed-in GPU Cloud and
Documentation pages also retain the application shell.

The header contains documentation access, theme selection, real support
notifications, and an account menu. Administrator navigation appears only for
an authenticated administrator role. `/admin` remains denied at the public
edge and uses a separate administration navigation when opened through the
private route.

The sidebar collapses on desktop and becomes a focused drawer on smaller
viewports. The content area uses a wider maximum width than the marketing site.

## Dashboard overview

`GET /api/v1/dashboard` returns authoritative account data from the commercial
service, scheduler snapshot, billing calculation, support unread state, and
account activity. The Overview page shows:

- running instances and active compute allocations;
- separate stopped workspaces retaining storage only;
- GPUs reserved only by active or transitioning compute;
- simulated balance and recorded open usage;
- current reserved hourly spending rate;
- estimated remaining runtime after recorded open usage;
- account notifications and support unread state;
- recent instances and recent account activity.

For a first-time customer, the page presents one concise getting-started path
instead of empty charts. The estimate is explicitly described as simulated and
is not represented as a payment or billing guarantee.

## Instances

The Instances page shows instance identity, state, GPU model and count,
distributed VRAM, environment, included CPU/RAM/SSD, running time, hourly rate,
accumulated cost, and browser actions. It polls status without taking focus from
an open confirmation dialog. Stop confirmation shows running cost, retained
SSD, storage-only cost, restart availability expectations and unsaved-state
warnings. Termination data loss remains a separate destructive confirmation.

Instance detail retains the existing monitoring, events, logs, lifecycle,
terminal, File Manager, JupyterLab, and conventional SSH sections. Quick links
from the list open the instance's monitoring view directly.

## GPU Cloud

The catalog keeps the redesign's table presentation and adds:

- city-level location filtering;
- availability breakdown for reserved/rented, internal-only, and
  standard-package capacity exclusions;
- host maximum and exact compatible quantity for the current environment;
- included CPU, RAM, and SSD per GPU;
- hourly GPU rate and additional-storage rate;
- compatible templates from exact-scope qualification records.

The standard package remains 8 vCPU, RAM equal to nominal VRAM, and 20 GiB SSD
per rented GPU. The UI explains that aggregate VRAM is physically distributed
and requires compatible multi-GPU software.

## Deployment

The GPU-first wizard remains the advanced workflow. It calculates all included
resources from the selected GPU count, exposes only qualified environments,
shows the authoritative quote, marks browser-only access as the default, and
makes personal SSH keys optional. Additional SSD and storage lifecycle are
shown before deployment. Idempotency keys and server-side quote validation are
unchanged.

## Coresome Apps

The homepage includes a curated application discovery section below live GPU
availability. It uses the existing visual language, actual qualified catalog
records and a prominent link to the complete Apps page; it does not invent
benchmarks, availability, locations or application promises.

The Apps page groups qualified records by use case (Image & Video Generation,
Language Models, AI Development, and later Training/Fine-Tuning or Audio when
those records are qualified). Each card displays its source license where
known, the application summary, the live starting simulated rate and a
customer-safe disabled reason when no exact host/GPU scope is available.

The application-first wizard keeps the choices short: compatible GPU,
model/workflow, local SSD and review. It derives the compatible GPU list and
the authoritative quote from the same backend endpoints as the GPU-first
wizard, explains why a recommendation was selected, and makes browser-only
access the default without asking for a personal SSH key. The review step
shows the exact resource package, storage lifecycle, estimated price and
browser readiness path before the scheduler accepts a reservation.

After `READY`, the instance page exposes the template-specific action such as
**Open ComfyUI**, **Open Ollama**, or **Open JupyterLab**. Guided application
pages use actual byte progress for model downloads, show application health
from the container, and provide the approved image/video/chat actions without
requiring SSH. Opening or reconnecting the application does not create a new
instance or price record.

Creative applications provide **Generate**, **Inputs**, and **Outputs** tabs.
Inputs accepts drag-and-drop or a normal multi-file picker, uploads up to
three files at once in bounded chunks, and shows confirmed bytes, speed,
progress, cancel, retry and resume controls. The same view shows an encrypted
storage meter and image thumbnails; a selected image can be handed directly to
ComfyUI. Outputs shows generated image thumbnails and playable video previews
with one-click direct downloads. Selecting multiple outputs starts a streamed
ZIP download. The files remain under `/workspace/ComfyUI`, so they are also
available in the existing File Manager.

## Billing and SSH keys

Billing clearly distinguishes simulated credit and displays balance, recorded
open usage, current compute plus storage-only rate, estimated runtime,
per-minute/hour/24-hour/720-hour totals, per-instance usage, compute,
running-storage and stopped-full-SSD charge kinds, and transaction history. It
states that Stop releases compute and keeps only full reserved-SSD billing,
while grandfathered snapshots retain their original terms.

The SSH Keys page explains that browser-only access requires no personal key,
how to create and identify a public key locally, and that public conventional
SSH ingress is not advertised.

## Security activity

Timestamps are normalized across Unix seconds, Unix milliseconds, ISO strings
with offsets, null, and invalid values. Display is explicit UTC. Known actions
use plain-language labels, while technical identifiers and owned resource IDs
remain available in a disclosure. Filters and bounded pagination support larger
histories.

## Responsive and accessibility behavior

The Phase 3A mocked browser regression checks nine routes at 390, 768, and
1440 px in both themes. The live workspace regression additionally checks
terminal and File Manager at 390, 768, 1024, 1280, 1440, and 1920 px in both
themes. Focus preservation, skip navigation, semantic controls, visible focus,
reduced motion, and local table scrolling remain in place.
