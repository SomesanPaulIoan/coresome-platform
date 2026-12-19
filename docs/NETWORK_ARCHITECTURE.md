# Network Architecture

## Management plane

The four rigs and the VPS already share the Tailscale tailnet. Phase 2A
reuses it and adds no VPN:

```text
Rig 1 100.121.132.6  \
Rig 2 100.106.202.56  > outbound mTLS -> VPS 100.119.169.43:9443
Rig 3 100.123.210.104/
Rig 4 100.80.13.40   /
```

The agent initiates every control-plane connection. No inbound agent port is
required on a rig. The VPS terminates Tailscale at an existing userspace node,
then Serve forwards 9443 to `127.0.0.2:29443`; the Coresome server still
requires a registered client certificate.

The admin API binds `127.0.0.2:29444`. It is intentionally absent from Serve,
Docker, Caddy, and the public interface. Database storage is a local file and
has no socket/port.

## Customer container network

The native runtime uses Docker bridge `coresome-instances`, with
bridge interface `coresome-inst0` and `enable_icc=false`. Each container
publishes workload SSH only on its rig's Tailscale IPv4 address. Public SSH
does not expose that listener directly; the Phase 3D ingress on the VPS
routes an authorized connection through the gateway's loopback Tailscale
SOCKS5 endpoint to the exact workload endpoint.

Two dedicated iptables chains enforce egress without replacing global tables:

```text
DOCKER-USER -> CORESOME-EGRESS              (forwarded traffic)
INPUT       -> CORESOME-HOST-INPUT          (container-to-host traffic)
```

Both jumps match only `-i coresome-inst0`. Other host, Docker, and production
rules remain in place.

`CORESOME-EGRESS`:

- returns `ESTABLISHED,RELATED` traffic first;
- drops destinations in `0/8`, `10/8`, `100.64/10`, `127/8`,
  `169.254/16`, `172.16/12`, `192.168/16`, `224/4`, and `240/4`;
- optionally drops configured public control-plane addresses;
- allows new TCP/UDP only to ports 80 and 443;
- requires Docker's embedded resolver for DNS; direct external DNS is blocked;
- rejects other new TCP/UDP ports.

`CORESOME-HOST-INPUT`:

- returns established replies needed for host-to-container published SSH;
- drops all other packets originating from the customer bridge that target
  host-local services.

The policy is installed in memory during provisioning and reconciliation.
The marker under `/run/coresome` detects a fingerprint mismatch. The agent
refuses to rewrite a differing policy while a customer container is active.
IPv6 on the customer bridge must remain disabled.

Each running instance also receives a dedicated nftables table named
`coresome_rate_<hash>`. The production defaults are 250 Mbps upload and
1000 Mbps download, using byte-rate token buckets. The table is removed on
stop/termination. Production rate values were restored after a 16/32 Mbps
canary measured approximately 2.20 MB/s upload and 5.88 MB/s download
including configured bursts.

## Adversarial verification

From CPU-only containers on Rig 2, with native Docker and no GPUs:

| Target | Result |
| --- | --- |
| `example.com:443` | HTTP 200 |
| DNS lookup | successful |
| Rig 2 Tailscale address | timeout/blocked |
| Rig 2 LAN address | timeout/blocked |
| Docker gateway `172.18.0.1` | timeout/blocked |
| VPS public address | timeout/blocked |
| metadata `169.254.169.254:80` | timeout/blocked |
| second customer container | timeout/blocked |
| public TCP 22/23/25 | `ConnectionRefusedError` |
| Docker socket inside container | absent |

The same checks passed through a provisioned single-GPU instance and between
two concurrent instances on Rig 3. Their `/workspace` files were not
interchangeable.

## Phase 3D public SSH ingress

The public customer SSH listener is `31.97.46.227:2222`. It is a separate
systemd-sandboxed Go service with no host SSH, Docker, database or private
network access. The path is:

```text
Internet client -> coresome-public-ssh :2222
  -> gateway Unix broker (peer UID checked)
  -> commercial ownership/key/account check
  -> control-plane ephemeral lease for one READY instance
  -> VPS loopback userspace Tailscale SOCKS5
  -> exact selected workload on its rig Tailscale address
```

The commercial route is an opaque `cs-<20 hex>` username, never a client
supplied destination. Only session channels reach the workload; direct TCP,
reverse tunnels, agent/X11 and stream-local forwarding are denied at both the
ingress and the hardened workload `sshd`. Connections poll authorization and
close on key revocation, suspension, Stop, Restart, termination or authority
failure. The public ingress firewall has an additive `CORESOME-PUBLIC-SSH`
chain and never replaces existing host, Tailscale or `zle-prod` rules.

## Future direct per-rig ingress

Phase 2A preserves these external port ranges for the future ingress layer:

| Rig | Reserved external range | Note |
| --- | --- | --- |
| 1 | `50000-50999` | |
| 2 | `51000-51999` | |
| 3 | `52000-52999` | |
| 4 | `50000-50999` | separate public IP/network |

These are reservations, not active listeners. The Phase 1 internal allocation
range remains `22000-22999` and is not a public ingress design.

Before direct per-rig public data paths are introduced, use dedicated authenticated SSH gateways and direct
per-rig data paths so high-volume SCP/SFTP does not transit the shared
Hostinger VPS. Administrative SSH must remain separate from customer traffic.
Browser services require an authenticated proxy with host-specific routing,
TLS policy, rate limits, and audit logs. Phase 3D's public SSH gateway is the
current approved control path; direct per-rig bulk ingress remains disabled.

## Abuse-control limitation

Port and private-network restrictions reduce obvious abuse, but unrestricted
Internet access on HTTP/HTTPS is not a complete public anti-abuse system.
Public launch requires an egress proxy or provider-level policy with DNS and
destination controls, bandwidth/connection limits, malware/provider block
lists, abuse reporting, and per-tenant accounting.
