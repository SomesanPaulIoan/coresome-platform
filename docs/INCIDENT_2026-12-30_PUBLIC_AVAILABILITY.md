# Coresome public availability incident on 30 December 2026

**P0 web service restored at 09:26:59 UTC.** The estimated interruption was 8 h 9 min, starting with the VPS shutdown request at 01:17:53. The first and last recorded HTTP 502s were 01:18:39 and 09:26:56, an observed span of 8 h 8 min 17 s. The exact first failed customer request is unknown. Restoration took 40 seconds from the first incident-response probe.

## Impact

Public pages, sign-in, the marketplace, GPU Cloud, Creator Studio, billing reads and browser gateways were unreachable through the affected ingress. The separate customer SSH gateway was down until 09:29:52. Caddy recorded 3,532 failed requests to the main hostname and three to Jupyter. All 3,535 were GETs, including monitoring and repeated polling. This count cannot identify how many people were affected.

The last rental usage interval closed at 21:40:27 UTC on 29 December. No usage interval overlapped the outage. Database checks found no new deployment, order, incoming payment webhook, wallet entry or usage meter update during the outage. Recovery made no changes to customer projects, balances or persistent workspaces. No test login, financial transaction, notebook, generation job or rental was created.

## Why the site failed

The QEMU guest agent recorded a shutdown request at 01:17:53. The VPS shut down cleanly and the new boot began at 01:18:22. The guest journal does not identify who or what requested shutdown. At 01:18:32 systemd tried to bind three Coresome sockets to the Docker bridge address and received `Cannot assign requested address`. Docker started at 01:18:34 and finished initialization at 01:18:39. The sockets stayed failed even after the bridge appeared.

At 09:26:19 all five requested URLs returned HTTP 502 in 89–185 ms. DNS and certificate validation succeeded. Both hostnames also failed over IPv4 and IPv6 on port 443. The commercial upstream returned 200 locally. The edge logs attribute every recorded 502 to a refused connection on the Coresome commercial or Jupyter bridge. Starting just the three sockets restored public HTTPS. The workspace socket had failed in the same boot.

The controller, commercial service and gateway each logged one PostgreSQL connection failure during boot and started again at 01:18:41. PostgreSQL's fatal connection messages were confined to the shutdown and boot minutes. They also stopped cleanly and started at 06:23:04 during the VPS daily package job. The ingress failure preceded that job and persisted after it. The controller had intermittent broken-pipe and TLS exceptions before and during the incident. The application journals showed no new tracebacks from recovery through 09:56:27. None explain the inaccessible bridge listeners. No kernel OOM kill was found.

### Release attribution

The previous evening’s [playback rollout](STUDIO_TIMELINE_PLAYBACK.md) restarted the gateway at 21:45:42 UTC. Its postchecks passed, and the VPS public monitor last passed before shutdown at 01:14:09. The live gateway differed from `studio-playback-bd2bc0f148e8` only in `gateway/static/creator-editor.js`. The installed SHA-256 matched the [approved release](evidence/studio-playback/final-activation.json). The same application processes served successful requests when the sockets came back. A rollback was unnecessary.

| Production component | Release observed after recovery |
| --- | --- |
| Commercial frontend and backend | `refinement-web-92f1ee3f008c` |
| Workspace and Jupyter gateway | `studio-playback-4fde3e92f796` |
| Controller and scheduler | `thermal-7654c90f88fe` |
| Customer SSH | `phase4-fdaad2e-public-ssh` |

## Actions in UTC

| Time | Operator action and verification |
| --- | --- |
| 09:26:59 | Started `coresome-public-commercial.socket`, `coresome-public-workspace.socket` and `coresome-public-jupyter-bridge.socket` after confirming the bridge address. The fixed bridge ports 29484, 29485 and 29486 began listening. |
| 09:27:06–09:27:29 | Checked exact paths and verified both health endpoints on IPv4 and IPv6. A second site confirmed public responses independently. |
| 09:29:36 | The legacy 8443 and 9445 relays still referenced Caddy’s former container address. Verified the current target with TLS and health checks, saved all three prior Coresome target files and checked for established connections. Retargeted the three legacy relays and used `try-restart` only on those Coresome proxy instances. The VPS public monitor passed. |
| 09:29:52 | Verified the existing SSH feature flags, broker socket, service identity and host fingerprint. Restored the existing TCP 2222 IPv4 and IPv6 connection limits, then started the customer SSH service. The published ED25519 fingerprint matched externally on both IP versions. |
| 09:34:39 | Installed `8d84261`. Each exact Caddy-facing socket now uses `FreeBind=yes` to tolerate a late bridge. A systemd configuration reload preserved all three listener start times. The global nonlocal bind setting remains off. |
| 09:37:57 | Installed `a78ad70`. Re-enabled the customer SSH unit for boot with a required, ordered firewall check. The one-shot helper ran successfully without changing the existing rules. The SSH daemon retained its original privileges and process. |
| 09:40:51 | Installed `f38beba`. A separate [one-shot resolver](../scripts/phase2c1/relay_targets.py) now verifies the running Compose identity, network and address before supplying the three legacy destinations under `/run`. It requires Docker to be active already. The unprivileged proxies receive only their fixed destination. Generated targets matched the TLS-verified values. All three relays subsequently idled and reactivated at 09:56:02 with a successful public monitor check. |

No response action rebooted a host, restarted or reconfigured Docker, Tailscale, Caddy or any shared service, changed DNS or TLS, or ran a migration or data restore. The protected Caddy, application and database container IDs and start times matched the initial response snapshot. Other sites, rig networking, GPU power policy, thermal guards and miners were left unchanged.

## Independent availability measurements

Both probe sites used public DNS, public IP routing, HTTPS GETs and normal certificate checks. Both names resolved to `31.97.46.227` and `2a02:4780:41:78d::1`. Cloudflare, Google and OpenDNS returned the same records during cross-checks. The two Let's Encrypt certificates validated for their hostnames and expire on 20 March 2027.

The Năsăud network returned the expected result for 204/204 IPv4 requests at 09:30:04–09:46:06, including the legacy relay health endpoints. In matched ten-second IPv4 and IPv6 health probes at 09:35:30–09:51:00, Năsăud passed 188/188 and Bistrița passed 173/188. No HTTP 502, 503 or 504 recurred in these checks or the Coresome edge error logs through 09:56:27 UTC.

After the final unit update, both networks tested the following paths once per minute, alternating IPv4 and IPv6. Năsăud ran at 09:41:11–09:56:12 and Bistrița at 09:41:23–09:56:24 UTC. Counts include timeouts in the denominator. Times are medians for completed, expected responses including DNS, TCP, TLS and download.

| Path | Expected HTTP | Năsăud passed | Median ms | Bistrița passed | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| `/` | 200 | 16/16 | 102 | 16/16 | 106 |
| `/login` | 200 | 16/16 | 115 | 16/16 | 101 |
| `/apps` | 200 | 16/16 | 116 | 16/16 | 101 |
| `/apps/video` | 200 | 16/16 | 114 | 16/16 | 97 |
| `/gpus` | 200 | 16/16 | 106 | 16/16 | 101 |
| `/gpu-cloud` | 200 | 16/16 | 102 | 16/16 | 97 |
| `/healthz` | 200 | 16/16 | 115 | 16/16 | 96 |
| `/api/v1/public/status` | 200 | 16/16 | 1,027 | 16/16 | 1,369 |
| `/connect` | 200 | 16/16 | 127 | 16/16 | 118 |
| `jupyter.coresome.eu/` | 404 | 16/16 | 115 | 15/16 | 120 |
| `jupyter.coresome.eu/healthz` | 200 | 16/16 | 118 | 15/16 | 105 |
| `jupyter.coresome.eu/connect` | 200 | 16/16 | 126 | 15/16 | 121 |

See the [aggregated measurements](evidence/availability-20261230.json) for p95, maxima, IP families, failed connections and per-rig continuity.

Chromium rendered the home page, password form, app catalog, five Studio hardware options, GPU Cloud and the GPU marketplace with no page exceptions or HTTP 5xx. The marketplace is [`/gpus`](https://coresome.eu/gpus). The `/marketplace` path serves a generic HTML shell with a page-not-found view. The Jupyter root returns the [gateway's expected anonymous 404](../gateway/server.py). Its health and connect pages returned 200. The public catalog reported ten apps and five Studio configurations. An unauthenticated request to the private workspace model endpoint returned 401.

## Data and infrastructure evidence

- All three Coresome PostgreSQL databases accepted read-only transactions. At 09:53:57 there were 18 connections against a limit of 40. The container was healthy, with no invalid indexes, no blocked queries at the check and no new deadlock in the incident logs. The 03:28:09 UTC encrypted backup recorded successful integrity, isolated restore and second-copy verification.
- The deployed billing reconciliation function checked 33,344 real ledger entries and 302 promotional entries by wallet or grant. All balance chains reconciled. There were zero negative wallets, duplicate ledger keys, duplicate usage meter IDs, missing or mismatched purchase credits or missing invoices for completed orders. These checks cover the internal ledgers. No payment-provider transaction was initiated.
- At 09:53:57 all four heartbeats were less than five seconds old. No active instances, unreleased compute allocations, GPU claims, local agent claims, allocation ports, open usage intervals, live browser sessions or customer SSH leases were found. Eleven historical failed storage rows dated 18 December were left intact. All four hosts reported zero customer-reserved bytes.
- The one-vCPU VPS had 2,834 MiB available out of 3,909 MiB at 09:46. Disk usage was 71% with 15 GiB available and inode utilization was 8%. Two one-second CPU samples showed 86% and 90% idle. Kernel listener overflow and drop counters were zero. The userspace Tailscale service and controller were active. The 09:56:02 public API check confirmed customer API and controller health, four hosts online, 20 GPUs available and zero reserved or rented GPUs. The independent monitor passed all six checks at 09:56:03.
- Local snapshots at 09:30:43, 09:44:12 and 09:53:57 confirmed 20 independent miners across Rigs 1–4 (4, 5, 6, 5). Container IDs, start times and PIDs matched. All 20 advanced accepted shares. All thermal timers remained active and 19/20 power limits matched the initial sample. At 09:51:45 the Rig 2 thermal controller logged sustained cooling and automatically raised one cap from 235 W to 240 W. The maximum measured core temperature across the three snapshots was 78 °C. No new Xid was found. The historical Rig 2 remapped-row warning remains. No qualification or safety threshold was changed.
- An isolated Linux network namespace reproduced the original address error on all three ports, then verified a connection through each early-bound socket after the address appeared. The firewall script remained idempotent on both families in an isolated namespace. Systemd verified the units. A clean checkout of `f38beba` passed 99 focused ingress, gateway, billing, monitoring and security tests.

## Remaining risks and follow-up

**Bistrița connectivity remains a separate risk.** The initial Bistrița sweep had 79 timeouts in 726 requests with a four-second connection deadline. The matched health checks with an eight-second deadline recorded 12 DNS timeouts and 3 TCP connection timeouts on that network. In the final route checks, 3 of 192 requests timed out there. Năsăud passed 192/192 in the same window. Several Bistrița rigs experienced failures together while the independent network succeeded. At 09:48:10 UTC the Bistrița probe missed both local gateway pings and received no A record from three independent resolvers within two seconds. Its two HTTPS requests timed out during name resolution. Năsăud received HTTP 200 at that same second in 197 ms on IPv4 and 97 ms on IPv6. Rig and router configuration were left unchanged. Investigate the Bistrița uplink and resolver path separately with the network owner. The precise fault location is unconfirmed.

1. Ask the VPS provider to identify the guest shutdown initiator and check maintenance notifications. Review automatic service restarts during the separate package job under change control.
2. Keep independent checks on the canonical HTTPS names, both IP versions, the customer SSH key and the three bridge sockets. The outside monitor first observed the web failure at 01:18:47, recorded delivery of firing alerts and recorded a web recovery at 09:27:02. It also reported intermittent earlier recoveries while Caddy continued logging connection refusals. Confirm that sustained critical outages reach an on-call person and require acknowledgement even amid intermittent network failures.
3. At the next approved maintenance window, verify cold boot, listener activation, SSH rate limits and public routes end to end. No production reboot was used to test this fix. The legacy resolver checks once per boot. If the protected proxy is independently recreated during a boot, verify its new address and legacy relay destinations before use.
4. For a recurrence, follow the [incident runbook](INCIDENT_RESPONSE_RUNBOOK.md). Check the bridge, upstream health and exact listener states first. Recovery copies of the previous Coresome units and relay settings are in the root-only VPS incident backup directory. Do not blindly restore stale container addresses or remove the SSH rate limit.
