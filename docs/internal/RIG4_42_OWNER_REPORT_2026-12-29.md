# Rig 4 owner inspection report and preflight checks

Operator record R4-42-20261229-1931 · 29 December 2026 UTC · [Incident](../RIG4_THERMAL_INCIDENT_2026-12-29.md) · [Return procedure](THERMAL_RECOVERY.md#remaining-supervised-work)

## Owner report

The infrastructure owner identified themselves as the person who visited the equipment. They reported that everything was in order and explicitly requested starting the Rig 4 RTX 5080 at PCI 00000000:42:00.0 after the 83°C event. This updates the [earlier account](FLEET_REQUALIFICATION_2026-12-29.md#owner-authorization). The operator logged the report at 19:31 UTC. The exact site visit time was not supplied. This record was opened here from the owner's report. No third-party inspection certificate, repairs, component measurements or fan observations are implied.

## Before any load

At 19:31:59 UTC the host matched UUID fingerprint 2f87dc3562e0, the model and PCI address. No workload held the GPU. Both inspection latches were set. The requested and enforced power limits, the mining profile and the AI profile were all 250 W. The core measured 29°C, draw was 18.60 W and reported thermal margin was 59°C. The controller, guard timer and agent were active. The host recorded no new Xid for this board after the trip. The fleet check at 19:32:03 UTC found 19 active miners and no GPU claims. Idle readings do not establish fan startup.

The [passive check and image verification](../evidence/thermal-recovery/rig4-42-owner-preflight.json) include 81 readings from 19:33:38 to 19:34:18 UTC. The largest sample gap was 0.529 s. The core stayed at 29°C, average board power readings ranged from 18.41 to 19.30 W and both automatic fan channels reported 0 RPM. The driver reported no hardware or software thermal slowdown and no power brake. The installed agent verified both image signatures and SPDX attestations against the expected Ubuntu CUDA and PyTorch CUDA digests and local IDs. No container was started by these checks.

## Handoff for the supervised test

The site visit is recorded. At the end of preflight, nobody had confirmed they were on site to observe fan startup during the test. The controller still required inspection clearance. Keep the limit fixed at 250 W. Establish an independent scheduling exclusion before acknowledging the host interlock and keep that exclusion through the supervised test. Record the on-site observer and actual cooling, airflow and connector observations when available. Do not treat this report alone as proof that the fans spun under load or as a passed qualification.
