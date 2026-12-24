# Rig 3 Internet Connectivity Recovery — 2026-12-24

## Outcome

Rig 3 Internet connectivity and all six RTX 5080 Pearl miners were restored
without rebooting the host, resetting a GPU, changing NVIDIA drivers, touching
Docker's daemon, or changing Rigs 1, 2 or 4. Every GPU produced accepted shares
during a final uninterrupted observation window from 11:31:14 to 11:41:22 UTC.

## Root cause

Rig 3's physical link was healthy: `eno2` negotiated 1 Gbps full duplex and
reported zero receive or transmit errors/drops. Its firewall had no host
outbound block, Docker networking was intact, and Tailscale remained Running.

At 06:36 UTC, systemd-networkd reinitialised `eno2` and accepted a DHCP lease
for `192.168.0.154/24` with gateway and DNS `192.168.0.1`. That address belongs
to a second TP-Link device on the same layer-2 segment. It answers ARP and
DHCP, but refuses DNS queries (`REFUSED`) and does not forward IPv4 Internet
traffic. The host therefore had a syntactically valid default route that did
not work.

The working TP-Link is `192.168.1.1` (MAC `3c:78:95:26:a8:1a`), used by the
other rigs. It is present on Rig 3's layer-2 segment, responds to ARP and DNS,
and forwards IPv4. Rig 3 had previously obtained `192.168.1.115/24` from this
router. IPv6 router advertisements from the working router remained available,
which is why IPv6 and Tailscale continued to work while direct IPv4 and the
miners failed.

## Reversible resolution

The original `/etc/systemd/network/10-eno2.network` was copied to
`/var/backups/rig3-network/20261224T110800Z/10-eno2.network` with mode `0600`.
The live configuration and version-controlled template use:

- address `192.168.1.115/24`;
- gateway `192.168.1.1`;
- DNS `192.168.1.1` with `8.8.8.8` fallback;
- IPv6 router advertisements retained for IPv6 routing.

The intermediate static configuration is also retained at
`/var/backups/rig3-network/20261224T113000Z/10-eno2.network`. The validated
non-secret template is checked in at
[`config/network/rig3-10-eno2.network`](../config/network/rig3-10-eno2.network).

Only Rig 3 was changed. `networkctl reconfigure eno2` applied the static route
while Tailscale and SSH remained active. The six existing miner sessions
remained in pool backoff after the network recovered, so their exact existing
`coresome-miner@<UUID>` units were restarted one at a time. Each produced one
new independent Pearl container:

| GPU UUID suffix | Original container | Recovery container |
| --- | --- | --- |
| `15f5fa6c` | `7523036e584a` | `a3435438e316` |
| `5c86d729` | `6c0197599091` | `05acaa87b8ed` |
| `281bcb28` | `89841066aa8e` | `b21695d413da` |
| `8473b220` | `03a245ff7d5d` | `9250400f4763` |
| `2804e3f2` | `92c400aacdfa` | `3be9ed763bb4` |
| `8939991c` | `8f15b1542537` | `619946dd925c` |

## Final verification

- DNS: `192.168.1.1` returned `NOERROR` for `example.com` in 3 ms; host
  systemd-resolved resolved `global.pearlfortune.org` to `43.174.218.73`.
- Direct Internet: TCP `8.8.8.8:443` and IPv4 HTTPS succeeded.
- Pearl: TCP `43.174.218.73:443` and a TLS 1.3 handshake to
  `global.pearlfortune.org` succeeded.
- Containers: six independent `coresome-pearl-*` containers and six matching
  active systemd units, one for each physical GPU.
- Final direct GPU state: all six at 100% utilization, 222–231 T/s, 294–320 W
  and 69–81 °C. No NVRM/Xid error was recorded since 06:00 UTC.
- Accepted shares during the final 10-minute window increased on every GPU:
  `15f5fa6c` +13, `2804e3f2` +2, `281bcb28` +4, `5c86d729` +2,
  `8473b220` +9 and `8939991c` +12.
- Direct accepted-share journal events since recovery began: 23, 14, 15, 9,
  15 and 19 respectively, totaling 95 across the six GPUs.
- Four-rig fleet: 4/4 hosts online, 20/20 GPUs present, all 20 at 100%, recent
  accepted shares on every rig, and approximately 4,869 T/s aggregate.

Short two-second probes of new public TCP connections occasionally time out on
both Rig 3 and the unaffected Rig 2 while established mining sessions continue;
this is a site-wide upstream latency characteristic. LAN loss to Rig 2 was
0/50 packets, and 15-second connectivity checks from Rig 3 succeeded.

Detailed measurements are in
[`evidence/phase11/rig3-connectivity-recovery.json`](evidence/phase11/rig3-connectivity-recovery.json).
