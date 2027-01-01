# Keeping the completed part of the five-board take

1 January 2027 UTC · The founder shortened the experiment. The 4090 [15 s take](PHASE_30_WALK.md) and both finished openings remain intact. The five-board continuation on Rig 4 stopped at the first new complete window. The available video on this rig is the five-second opening. The second window exists in latent form. It still needs joint VAE decoding and visual review before anyone can claim ten seconds of good footage.

## What was saved

The qualification session matched its original device set, signed reservation, verified SSH destination and input digests before accessing its own temporary workspace. The checkpoint transfer waited for a valid, stable ZIP and verified the CRC, byte count and remote SHA-256. The receiving end checked finite FP32 data, the original anchor and the three inherited motion cells byte for byte before writing a new local file, syncing it to disk and reading it back. Only then did the specific launcher's signal handler receive a cancellation. Some computation could continue during the transfer. No further completed window was present at capture.

| Item | Recorded value |
|---|---|
| First new window | Seed 31101, 48,046,348 bytes, 23 cells including four inherited cells |
| NPZ SHA-256 | `74fe94146a3a5dd45e5a7504cc5c9cde53d944b527eccbd084e6a6ca7a1dea21` |
| Joined state | 39 cells including the anchor, equivalent to 152 motion pictures before presentation trim |
| Joined FP32 bytes SHA-256 | `7f1c0abedd9bc657d0e87b1bafefbc02cd489bdbf361f0903bb8dcbf1f1136ac` |
| Next input | Window index 2, seed 31102, conditioning SHA-256 `0477ff81bc232dd446b7a4304fad394bc67608ff38301c640707421584b9e498` |
| Private recovery archive | `/mnt/data/phase30/Rig4-Resume.zip`, 181,932,594 bytes, SHA-256 `052eed11fcbab585754eab72a70a8b9d584669ba03ef2ee714dbac8d84a880a0` |

The [offline recovery tool](../scripts/phase30/safepoint.py) checks both states, rebuilds the two-window input, verifies the original launch files and writes a separate resume recipe. The archive includes the initial native and interpolated video, launch code, exact settings, both arrays, scheduler receipts and external telemetry. The archive was extracted separately, checked and replayed through the prefix loader without GPU generation. The original signed launch remains unchanged. Resuming would require a new allocation and is outside the current short tests.

## Operation and limitations

- 475 external samples and 4,223 resource counter records. Highest sampled GPU temperature 68 °C. Maximum sampled VRAM by recorded board order was 15,637 / 14,479 / 15,707 / 14,475 / 15,637 MiB. No cgroup OOM or OOM kill at handoff. These readings cannot recover the unreturned in-process CUDA events, exact step times or allocator peaks.
- 21,370.913 s in Ready for this continuation attempt. One closed interval across five 5080s, $8.014092 internal equivalent at $1.35 per group hour, including the partial work. No customer charge.
- The scheduler confirmed termination and storage release. An independent snapshot confirmed five distinct mining containers with positive hashrates, all five available, healthy and without orphan claims. Both Rig 4 Full HD intervals were closed. The separate three-board Wan trial started only after this verification. Other active hosts were left alone.
