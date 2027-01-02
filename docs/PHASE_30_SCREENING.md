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

## Native Full HD qualification room · 2 January 2027 UTC

The first private selection includes the frozen opening, the two 4090
precision trials by seed, both paired guidance studies, text-only A14B,
the matched-noise control and the common-decoder comparison. Extract the
ZIP before opening `index.html`. Use the simultaneous strips to check
timing, then open the individual Full HD files before judging details.
Archive timestamps and randomized labels give no model assignment.
Each ballot remains on the reviewer's computer. Download it before closing.

| Private release | Number of program entries | SHA-256 |
|---|---:|---|
| Selectie-01-short.zip | 10 | `caf1fd243d59056f75342c01958836f528fe8877871ab8d8b1cda6d64c20f7b5` |
| Selectie-01-full.zip | 13 | `14fa0f9bea821c30cc4d3dc0fc55f13d4769a905f2c1252d271702b420955212` |

The [builder](../scripts/phase30profile/collection.py) verifies the
original ZIP contents against the source folders and manifests, checks
the receipt of every precision and seed pair and copies only an explicit
list of movies. It refuses to overwrite a screening. The full room also
links directly to each of eight anonymous reviews. The synchronized
files use reduced-size tiles except for the side-by-side 48 GB controls.
The native files include the right context needed for interpolation.
The anonymized one-second playbacks have 30 pictures each.

The extracted archives passed checksum, network isolation and playback
tests on Chrome 158, Firefox 141 and WebKit 26. The initial local WebKit
backend returned to time zero on manual seeks with native loop enabled.
The updated rooms replay on the ended event. Tests now check actual time
after advancing one picture, returning and opening a nested ballot.
They also verify stopping when repeat is disabled, mobile layout and
local vote export. Browser checks establish playback behavior only.

Rebuild in an internal checkout with the private receipts and original
archives mounted. Use fresh output names for every run. The optional
`--i2v` flag requires the completed 5080 study. The optional `--pair`
flag requires both complete I2V studies. Supply the same flags to the
browser checks.

```sh
python -m scripts.phase30profile.collection /mnt/data/phase30 "$new_room"
node scripts/phase30profile/collection.cjs "$extracted_room"
```

## Matched Full HD screening and reconciliation · 2 January 2027 UTC

Extract each screening into a separate folder. Open its `index.html`.
Start with the approved five seconds in Premiere. Use Duel before looking
at the identified replay. Score in motion and step through the feet at
frames 16–22. The program entries cover two seeds. The short trials
display one second each. Review the [limits of these observations](PHASE_30_WAN_CONTROL.md)
before interpreting apparent speed or visual differences.

| Private ZIP | Contents | SHA-256 |
|---|---|---|
| Premiere-Highlights | 14 entries, including matched strips | `8ac3f39bf887f8cd8c91fc3272cc0861ab74ad1412434c2d375d3f92f026c63a` |
| Premiere | 17 entries, 12 links to anonymous ballots and source views | `57a150a9548f5e765ec57e0f6644c2a98908010b8effaff1098a2edb732cfd5d` |
| Duel | Six randomized triplets, synchronized and individual movies | `ed8415ccaa019caf77d5a97786534edaafb3f3bdc07b451420161258f5b5d114` |
| Replay-32GB | Original FP8 sources from the two- and three-card 5080 runs and verified shared playbacks | `56308c95e69e89980ed448171bf300050c813c172e48bd8b46d6e18ea75c2282` |
| Control-19 | Rejected adapter trials against guided controls | `ee5c60b45ecb0e94fd201fe127156767363f5f7985254bbb0552558609c224aa` |

The [Duel builder](../scripts/phase30profile/faceoff.py) matches the
image, prompt pair, named seed and precision category across LongCat on
two 4090s and image-conditioned Wan on two 4090s and three 5080s.
All have 48 GB nominal aggregate memory. Only the two Wan studies have
the same sampler settings. The input field and conditioning digests
vary across device families. Study-05 and Study-06 hold the generated
starting field fixed within each host and seed. Use these separate
studies for precision decisions. The six records in the
[comparison table](evidence/phase30/i2v-comparison.json) omit the local
randomization key. No founder verdict has been entered.

The fresh Premiere archives and Duel passed extraction, SHA-256, playback
and local navigation checks in Chrome 158, Firefox 141 and WebKit 26.
The tests observed zero network requests. Votes and assignment keys stay
outside the technical evidence. For an independent rebuild use a fresh
destination. A fresh randomization will give a different archive hash.

```sh
python -m scripts.phase30profile.faceoff /mnt/data/phase30/Profile "$new_duel" "$ffmpeg"
node scripts/phase30profile/blind.cjs "$extracted_duel" ABC
```

### Cost scope at 10:14 UTC

Two independent [ledger](../scripts/phase30profile/ledger.py) reads
produced the same [23 closed intervals](evidence/phase30/qualification-ledger.json)
and zero open video intervals. This covers the five Phase 30 worker
prefixes. The HD runs account for USD 28.547364, precision and profiling
for USD 18.092051, Dual for USD 2.100045 and the short control for USD
0.365828. The internal equivalent totals USD 49.105288, including USD
12.606133 across six intervals without a complete worker return. A
partial return can include usable saved footage. The interval count
cannot establish an editorial acceptance rate. Customer funds were not
used. GPU telemetry covers 6.53245 kWh across 15 intervals. Eight lack
complete board energy records. This excludes CPU postprocessing and
other system power. No cost per accepted second can yet be claimed.

The historical return checks describe each allocation's release. Rig 4
later lost telemetry in a [separate incident](RIG4_NVML_INCIDENT_2027-01-02.md).
