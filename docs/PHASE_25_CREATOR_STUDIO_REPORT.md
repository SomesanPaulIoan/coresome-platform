# Creator Studio release report

## December 28 production follow-up

See the [current release decision and requirements matrix](PHASE_25_1_ACCEPTANCE.md). The follow-up started from `fac52679a9fc93a9278cdc10e930fb2a5cc5149e`. Production browser acceptance created a complete 32.33-second film in one signed Pro rental. [First Light provenance](evidence/phase25-1/first-light.json) records the prompts, eight conditioned handoffs, original audio, inputs, output hash and metered time. Read the [customer guide](CREATOR_STUDIO_EDITOR.md) for the controls available on an eligible rental.

## Original Phase 25 release record

28 December 2026 · Founding Beta · **Partial release**

The [two-product deployment page](https://coresome.eu/apps/video) and applicable public guides are live. The authenticated Essential lifecycle passed on the installed Studio version. The multitrack editor, commercial metadata changes, cross-model queue and music integration are source candidates. They have not replaced the production workspace runtime. The mandatory all-in-one customer film and its full production screen recording remain outstanding.

## Starting point and rollout

The repository and origin/main began at `51a3e49e1a29f18a7bc205f68a9662368676a180`. The [previous acceptance report](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md), [native profiles](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md) and [security handoff](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) distinguish individual hardware qualifications from a shared model library. The live preflight matched the prior frontend and workspace releases. The project preserved Founding Beta eligibility, authentication, MFA, scheduler authority, signed quotes and the separate GPU Cloud flow.

Work proceeded from exact renderer and allocation contracts to selection and scheduling, project storage, editing and export. Private hardware trials exercised the queue. A restricted static rollout followed the regression suite, browser checks, backup and resource recovery. New model grants and the commercial editor deployment remain gated.

* [Static release receipt](evidence/phase25/catalog-release.json) records `phase25-web-db5a6fe828f1`, rollback target `phase243-web-0384be731c82`, the matching public JavaScript checksum and no service restarts. The prior assets are retained. The encrypted backup passed restore and second-replica checks at 17:02:55 UTC. Existing financial counters, workloads and protected site container identities were checked across the change. The release script rolls back the web symlink on check failure. No production database migration was run.
* [Final service check](evidence/phase25/final-health.json) records the unchanged workspace release `phase243-workspace-457a060cd83e`. All nine required services were active. The two protected educational sites and the live video page returned HTTP 200. Unauthenticated administrative checks required authentication. No real payment, customer funding adjustment, public access change or external media publication was made.
* Source `37dd39f` contains the candidate editor, workspace queue, media validation, portable edit support, model registry, music worker, test harnesses and budget metadata. `7aa487b` removes the withdrawn model family from the current roadmap and classifier. Historical reports remain historical evidence. The deployed bundle predates that classifier cleanup. No such model is selectable.

## Product and verification

[Essential and Pro](PHASE_25_CREATIVE_WORKSPACE_MATRIX.md) share the editor policy. The selector shows measured value and speed guidance only within an eligible workload, dynamically includes model limits, GPU memory, location, CPU, RAM, SSD and hourly rate, and requires a signed review. Legacy models have a compact secondary entry. Related application pages reuse price and benchmark selection where available. Uniform end-to-end testing across every non-video application is incomplete.

[Desktop and mobile evidence](PHASE_25_VIDEO_EDITOR_ACCEPTANCE.md) includes the old and new interfaces. The [first live authenticated pass](evidence/phase25/catalog/live-qa.json) recorded seven signed reviews, two disabled choices and an offer changing during recovery. The [public pass](evidence/phase25/catalog/live-public.json) and [second authenticated pass](evidence/phase25/catalog/live-stable.json) each checked all five packages at both widths. All ten signed prices matched between passes. The [signed customer launch](evidence/phase25/customer-essential.json) verified the selected price, job acceptance, decoded preview and project and media recovery through Stop/Start. No real customer identity was used.

[656 backend tests](evidence/phase25/regression.txt) passed without skips against an isolated PostgreSQL 17.12 test instance. The suite includes the previous 643 cases and [13 additional tests](../tests/test_phase25_studio.py). Production web and workspace bundles, TypeScript, 41 documentation articles and 62 code blocks passed. The first baseline run revealed a test database URL that lost the local socket host. Moving the socket to the encoded URL authority fixed the harness. No production database was used for regression.

[Private Wan experiments](PHASE_25_MULTI_MODEL_RUNTIME.md) demonstrated two model changes per rental on both primary Pro candidates. [Local music qualification](PHASE_25_AUDIO_GENERATION_QUALIFICATION.md) demonstrated original instrumental synthesis on one 4090 and after Wan on four 4090s. The [editor test](PHASE_25_VIDEO_EDITOR_ACCEPTANCE.md) used the browser and actual media queue for two short H.264/AAC exports. The branded version uses source clips and a soundtrack from the same internal allocation, then a separate local browser session. Its private screen capture covers editing and export only. The review archive includes original media, thumbnail, timeline decisions and SHA-256 provenance. An isolated fixture has no customer project seal.

## Cost and recovery

The owner separately authorized this campaign. No prior allowance was carried over, no payment was initiated, and there was no credit top-up. [Internal scheduler accounting](evidence/phase25/ledger.json) and [test account usage](evidence/phase25/customer-essential.json) are separate.

| Work | READY seconds | USD |
|---|---:|---:|
| Four internal READY intervals, including the stopped timestamp test | 1,851.909 | 0.687926 equivalent |
| Browser attempt interrupted before READY | 0 | 0 |
| Browser project save and timed-out generation test | 57.134 | 0.00555472 internal credit |
| Signed TI2V run, both READY intervals | 97.038 | 0.00943428 internal credit |
| Total value of tests, using rounded internal equivalent | 2,006.081 | 0.702915 |

The dedicated QA credit decreased by $0.014989. The internal scheduler jobs did not debit a customer ledger. The [final physical check](evidence/phase25/recovered.json) recorded four online hosts, 20 independent miners with accepted shares, zero new Xids, no claims, orphans, active instances, unreleased test storage, overlapping intervals or open test usage. Seven test allocations were terminated and one failed with confirmed release before READY. All seven READY intervals closed. [Before](evidence/phase25/pre.json) and [after](evidence/phase25/post.json) hashes show unchanged per-UUID power limits and identical miner sets on both untouched hosts. The 4 × 4090 and 5 × 5080 receipts separately verify the unaffected fifth and sixth miners. The temporary offline database was stopped and its test container removed. The verified temporary music weights were removed.

## Release blockers

The four-4090 mount set lacks A14B I2V and the five-5080 set lacks TI2V. Neither package passed all advertised workloads. The private music checkpoint lacks a released read-only cache, complete repack notice review and listening acceptance. Sound effects have no qualified loader. Smaller Essential combinations require a distinct tested low-memory path. Host-specific helper changes, signed cache and image acceptance, new editor migration and recovery, real authenticated switching and full production audiovisual delivery are outstanding. No public model activation follows from a successful private sample.

Independent review of the shared kernel and NVIDIA driver, hardware sanitization evidence and risk acceptance remain outstanding. No hostile-tenant or hardware erase guarantee was added. The [customer guide for the new controls](CREATOR_STUDIO_EDITOR.md) is staged with the candidate. The [current production guides](https://coresome.eu/docs/video-generation) describe only the released workflow.
