# Which take would we keep?

**Keep the four-4090 beach walk as the creative reference.** Watch the shared glance, the hand through the hair, then the three separate exits at roughly 16.6, 21.5 and 23.9 seconds. Those choices make the walk feel like a scene. The camera crowds the actors and turns to sea late. Look closely at foot contact and how often the center and right women take the same step. Keep this take for further work. Withhold commercial acceptance.

## Watch in this order

1. Play the synchronized full-rig beach comparison once at normal speed. Use the blind view before revealing the machines. Both takes are 30 seconds from a single continuous generation trajectory, 1280 × 720 at 15 fps. Each has six overlapping generation windows and one shared decode. Neither uses retiming or editorial cuts.
2. Watch again from 13 seconds. On the five 5080s, one dress changes, people reappear and unoccupied fabric crosses the lens. Open the motion inspector to follow the left edge frame by frame. A count of zero tracked people still leaves visible fabric.
3. Compare the earlier fashion edit with the walk. This illustrates creative progress across different productions. For a controlled change, look at the same-source 5B replay and the matched short trials instead.
4. Watch the perfume orbit and the oblique villa move. The gentler orbit preserves amber and shows the bottle's side. The villa move reveals the roof return. Neither establishes unseen geometry, a complete physical tour or accurate product lettering. Inspect the failed high-resolution refinement for double contours.

## What went wrong in Phase 29.12

The two phases shared the same five-billion-parameter model. The earlier team generated its strongest shots on a 1920 × 1088 grid. The later workflow started at 832 × 480, about 19% as many pixels, and enlarged them. More GPUs ran separate jobs. The later export size hid that difference. Editing, shot choices and source differences also matter. The [regression report](PHASE_30_REGRESSION.md) separates the evidence from the inferences. All nine opening-wave sources replayed byte for byte.

## What the Pro hardware bought

Splitting the same denoiser's positive and negative predictions changed runtime without improving the matched image. Sharding the much larger model made a different performance possible. One full-rig sample used all four or five devices. It also exposed how sensitive a long take can be to small initial changes. The [full results](PHASE_30_RESULTS.md) include failures, shot timings and remaining defects.

| Complete 13.6B take | Time from Ready | Internal equivalent | Decision |
|---|---:|---:|---|
| 4 × RTX 4090 | 4 h 48 min 23 s | $6.729102 | Preserve the performance |
| 5 × RTX 5080 | 6 h 52 min 56 s | $9.290974 | Reject the exit |

The [closed study](evidence/phase30/accounting.json) used 20 internal rentals, 81 GPU intervals and **$36.848077 equivalent** including failures. No customer funds were used. All 20 miners had positive hashrates at reconciliation. No claims, test instances, open billing intervals or orphans remained. No unrelated miner changed identity. The [take register](evidence/phase30/takes.csv) includes missing outputs from a memory failure. Technical delivery and creative acceptance are separate.

The new direct Full HD study has a separate account. Nothing in this archive promotes the 720p walk or its derivatives to native Full HD. No model or edition has been released by this study. Consult [model rights](PHASE_30_MODELS.md) before considering any additional checkpoint.
