"""Private, serialized Phase 29.8 canaries using the existing signed workspace and scheduler."""
import argparse
from decimal import Decimal
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import sys
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase29 import qualify as q
from scripts.phase297 import trials as old

PREFIX = "video298-"
# Round the verified opening balance down. Integer microdollars per hour per board.
CAP = 431800
RATES = {"rig2": 350000, "rig4": 270000, "rig1": 200000}
ORIGINAL = "464f609de931a4221808c5bf8a684875dc9e0151dd2f45dbb3b75ca321fc7e76"
BRACKET = "4158d87f308151e973a1236ac44c939b9b6853cf6ce7d8fb870730f3b2c75789"
WALK = ("One full-body wide tracking shot of exactly three fictional adult women in their early thirties "
        "walking together towards the camera barefoot at the edge of a tropical lagoon. Luxury resort fashion "
        "campaign. Left, a woman with dark curly hair in an ivory one-piece swimsuit. Center, a woman with "
        "a brown bob in a coral one-piece swimsuit. Right, a woman with a dark braid in a teal one-piece swimsuit. "
        "Relaxed natural strides, swinging arms, sea breeze, footprints in wet sand. Smooth camera tracking "
        "backward at walking pace. Clear golden sunlight, realistic proportions, distant palms, level horizon.")


def budget(rows, rig, count, limit):
    cost = 0
    for row in rows:
        if not row["name"].startswith(PREFIX):
            continue
        host = row["name"].split("-")[1]
        seconds = Decimal(str(row["billable_seconds"]))
        if not row["stopped_at"] or not seconds.is_finite() or seconds < 0:
            raise ValueError("Reconcile all previous trials before reserving another.")
        cost += math.ceil(seconds) * row["gpu_count"] * RATES[host]
    if cost + (limit + 180) * count * RATES[rig] > CAP * 3600:
        raise ValueError("Insufficient allowance including shutdown reserve.")
    return math.ceil(cost / 3600)


class Trial(old.Trial):
    prefix = PREFIX

    def __init__(self, args):
        self.pins = dict([q.caps.WAN_CACHE])
        self.files, self.batches, self.params = {}, [], {}
        self.mode = args.mode
        self.add(old.HERE/"supervisor.py")
        self.add(q.HERE/"wan.py")
        self.probe = (old.HERE/"probe.py").read_text()
        self.digest = hashlib.sha256(self.probe.encode()).hexdigest()
        if args.mode == "stills":
            from coresome import image_studio as studio
            assert (args.rig, args.count) == ("rig1", 1)
            self.limit = 460
            self.scope = "comfyui-image-" + studio.FLUX
            self.pins = dict([studio.PINS[studio.FLUX]])
            for path in (ROOT/"coresome").glob("creator_*.py"):
                self.add(path)
            for name in ("application_server.py", "image_studio.py"):
                self.add(ROOT/"coresome"/name)
            self.add(Path(__file__).with_name("reference.py"), "setup_case.py")
            front = ("Front view, wide horizontal luxury resort fashion photograph. Exactly three adult female "
                     "professional fashion models aged 32, 35 and 38 walking towards the viewer side by side, "
                     "separated by clear gaps. Three full bodies, feet visible, wet sand in foreground. "
                     "Left: tall Black woman with short curly hair, ivory one-piece swimsuit. Middle: brunette "
                     "with chin-length bob, coral one-piece swimsuit. Right: tan woman with long dark hair, "
                     "teal one-piece swimsuit. Natural expressions, eyes forward. Sparse palm trees to the left, "
                     "turquoise waves on the right, clear afternoon sidelight. Authentic skin texture, crisp eyes, "
                     "fabric texture, magazine photography, eye-level 50mm lens, space above and below.")
            self.params["references"] = [(f"trio-{i}", front, 29830+i) for i in range(4)]
        elif args.mode == "coverage":
            assert (args.rig, args.count) == ("rig1", 1)
            from coresome import creator_music as music
            self.limit = 1540
            self.pins[music.MODEL] = music.REVISION
            self.add(Path(__file__).with_name("score.py"), "setup_case.py")
            self.add(ROOT/"coresome/creator_music.py")
            self.params["cues"] = [
                ("neroli", "Contemporary luxury fragrance film, glass mallet notes over a taut analog bass "
                 "ostinato, finger snaps, brushed metal percussion, a rising string chord and a soft resonant "
                 "finish. Precise intimate studio production, restrained and sensuous.", 29896, 18, 96),
                ("azul", "Airy balearic instrumental, a refined beach villa campaign. Elegant nylon string "
                 "guitar, transparent electric piano chords, slow bass, brushed shaker and soft deep house "
                 "kick. Warm sunset, hopeful, unhurried. Resolve into a soft sustained final chord.", 29895, 34, 96)]
            refs = args.data/"phase298/rig1-campaign"
            prior = json.loads((refs/"trial.json").read_bytes())
            assert prior["mining_restored"] and prior["storage_released"]
            for name in ("turn.mp4", "coast.mp4"):
                self.add(refs/name)
                assert hashlib.sha256(self.files[name]).hexdigest() == prior["artifacts"][name]
            for name in ("drone.png", "night.png", "Perfume-native.png"):
                self.ref(args, name)
                paired = json.loads((args.data/"phase298/rig2-repeat/trial.json").read_bytes())
                assert hashlib.sha256(self.files[name]).hexdigest() == paired["input_sha256"][name]
            # Change the subject instruction first. Keep seed and history fixed.
            def job(name, source, prompt, seed, steps=20, target=(1024, 576, 129), shift=5):
                self.batches.append([dict(output=name+".mp4", source=source, prompt=prompt, seed=seed, steps=steps,
                                          target=list(target), overlap=9 if source.endswith(".mp4") else 0, shift=shift)])
            job("pan", "turn.mp4", "The camera pans smoothly right towards the open turquoise ocean, "
                "leaving the three adult women behind on the left. They keep walking together naturally "
                "and pass out of view on the left. By the end we see only gently breaking waves on white sand. "
                "One continuous beach shot with a level horizon in warm afternoon light.", 29843)
            job("pass", "turn.mp4", "A locked camera. Three adult fashion models walk past the lens at a normal "
                "pace. The woman in white passes on the left, the women in coral and teal pass on the right. "
                "The space between them opens up to an empty beach with palms. A single unbroken shot.", 29855, 24)
            job("arc", "coast.mp4", "The camera moves in a smooth leftward arc into a side view of the three "
                "adult women in ivory, coral and teal. Their strides shorten, they slow to a walk, gazing at "
                "the water. The shoreline turns behind them as the camera moves. One continuous take.", 29842)
            job("day", "drone.png", "An architectural photographer films this exact modern seaside villa. "
                "A tiny, slow push forward. The vertical wooden slats stay perfectly straight. A light breeze "
                "in the palm trees, subtle reflections on the glass. Continuous shot in warm sunshine.", 29701, 22,
                (1024, 576, 121))
            job("blue", "night.png", "Steady tripod view of this exact modern white villa at dusk. Palm leaves "
                "sway slightly in the breeze. The lit windows reflect gently in the pool. Still architecture, "
                "one continuous shot, restrained movement.", 29704, 22, (1024, 576, 121))
            job("amber", "Perfume-native.png", "Subtle ten-degree clockwise camera arc past the front face of "
                "a fixed square perfume bottle with a closed cylindrical copper cap. The warm amber liquid "
                "stays still. Soft reflections move over the glass. One continuous slow product shot.", 29702, 22,
                (576, 1024, 121))
        elif args.mode == "study":
            # Keep the entire conditioning tail, noise seed, words and latent grid identical.
            assert (args.rig, args.count) == ("rig1", 1)
            self.limit = 660
            assert hashlib.sha256(self.files["wan.py"]).hexdigest() == BRACKET
            previous = args.data/"phase298/rig1-coverage"
            baseline = json.loads((previous/"trial.json").read_bytes())
            assert baseline["mining_restored"] and baseline["storage_released"] and not baseline["guard"]
            assert baseline["input_sha256"]["wan.py"] == ORIGINAL
            first = baseline["batches"][0]["shots"][0]
            assert (first["output"],first["sampler"],first["scheduler"],first["guidance"]) == ("pan.mp4","uni_pc","simple",5.)
            assert first["seed"]==29843 and first["steps"]==20 and first["shift"]==5
            assert first["target"] == [1024,576,129] and first["context_frames"] == 9 and first["source"] == "turn.mp4"
            assert hashlib.sha256((previous/"pan.mp4").read_bytes()).hexdigest() == baseline["artifacts"]["pan.mp4"]
            self.add(args.data/"phase298/rig1-campaign/turn.mp4")
            assert hashlib.sha256(self.files["turn.mp4"]).hexdigest() == baseline["input_sha256"]["turn.mp4"]
            for name in ("uni_pc","dpmpp_2m","euler"):
                self.batches.append([dict(output=name+".mp4", source="turn.mp4", seed=29843, steps=20, shift=5,
                    overlap=9, target=[1024,576,129], prompt=first["prompt"], sampling=[name,"simple",3.5])])
        elif args.mode == "automatic":
            from coresome import creator_music as music
            from scripts.phase297.cases import prepare
            assert (args.rig, args.count) == ("rig1", 1)
            prepare(self, argparse.Namespace(**(vars(args) | {"mode": "director"})))
            self.limit = 1320
            # Reuse only a matching, prior completed vision result. Remove the
            # downloader entirely from this job, including the fallback path.
            prior = json.loads((args.data/"phase297/rig1-planned/trial.json").read_bytes())
            assert prior["brief"] == self.params["brief"] and prior["pins"] == self.pins
            for key, raw in self.files.items():
                if key.startswith("input-") or key in ("creator_storyboard_cpu.py", "creator_reference.py", "setup_case.py"):
                    assert prior["input_sha256"][key] == hashlib.sha256(raw).hexdigest()
            assert prior["phase"] == "render" and len(prior["artifacts"]) == 6
            del self.files["weights.py"], self.files["setup_case.py"]
            self.params["vision"] = dict(brief=prior["brief"], plan=prior["plan"], pairing=prior["pairing"])
            self.params["brief"] += " Music: elegant instrumental music with a gentle island rhythm."
            self.params["retry_cap"] = 2
            self.pins[music.MODEL] = music.REVISION
            for module in ("creator_music", "creator_media"):
                self.add(ROOT/"coresome"/(module+".py"))
            self.add(Path(__file__).with_name("score.py"))
            self.add(Path(__file__).with_name("direct.py"), "setup_case.py")
        elif args.mode == "campaign":
            from coresome import creator_music as music
            assert (args.rig, args.count) == ("rig1", 1)
            self.limit = 1510
            refs = args.data/"phase298/rig1-stills"
            self.add(refs/"trio-0.png", "trio.png")
            digest = hashlib.sha256(self.files["trio.png"]).hexdigest()
            assert digest == json.loads((refs/"trial.json").read_bytes())["artifacts"]["trio-0.png"]
            assert digest == "88d4df3def1d2ac863eba47d3facdfa3d483b9ec9c7ad9ce3c0a56819b387cc8"
            self.pins[music.MODEL] = music.REVISION
            self.add(Path(__file__).with_name("score.py"), "setup_case.py")
            self.add(ROOT/"coresome/creator_music.py")
            self.params["cues"] = [("tide", "Energetic tropical deep house for a summer beach fashion show. "
                "Four on the floor, syncopated marimba, rolling warm bass, airy pads, a bright new melodic phrase "
                "on muted guitar, subtle shakers, uplifting, polished dance mix, short decisive ending.", 29832, 32, 120)]
            look = ("A continuous live action fashion film. Exactly three adult women in their thirties in "
                    "one-piece swimsuits walk side by side towards the camera on wet sand. Left, short curly hair "
                    "and ivory swimsuit. Center, brown bob and coral swimsuit. Right, long hair and teal swimsuit. "
                    "A soft breeze lifts their hair. Waves wash ashore on the right, palms on the left. "
                    "Golden sun, level horizon, natural strides and relaxed swinging arms. ")
            for i, (name, action) in enumerate((
                ("walk", "The camera tracks smoothly backwards at the same pace, keeping all three in view."),
                ("coast", "Continue walking in the same direction. The camera slowly pulls farther away, "
                          "tracking backwards faster than the women walk. Footprints appear in wet sand."),
                ("turn", "Gradually slow down. The women take shorter steps as the camera arcs smoothly to "
                         "the left around the group, revealing more of the turquoise ocean behind them."),
                ("exit", "The camera comes to a stop. The three women walk past the camera to the right "
                         "and naturally exit the frame, leaving an empty beach and rolling surf."))):
                overlap = 9 if i else 0
                self.batches.append([dict(output=name+".mp4", source=source if i else "trio.png",
                    seed=29840+i, steps=20, shift=5, overlap=overlap, prompt=look+action,
                    target=[1024, 576, 120+(overlap or 1)])])
                source = name+".mp4"
        elif args.mode == "paired":
            assert (args.rig, args.count) in (("rig2", 4), ("rig4", 5))
            self.limit = 330 if args.count == 4 else 380
            jobs = []
            prior = json.loads((args.data/"phase297/rig2-matched/trial.json").read_bytes())
            latest = json.loads((args.data/"phase297/rig2-stage10/trial.json").read_bytes())
            assert latest["input_sha256"]["wan.py"] == ORIGINAL
            assert hashlib.sha256(self.files["wan.py"]).hexdigest() in (ORIGINAL,BRACKET)
            for i in (0, 3, 1):
                name, ref, prompt = old.shots()[i]
                self.ref(args, ref)
                assert hashlib.sha256(self.files[ref]).hexdigest() == prior["input_sha256"][ref]
                target = [1280, 736, 121]
                if name == "bottle":
                    target = [736, 1280, 121]
                    prompt = ("Slow continuous arc shot. The camera moves right around this single fixed square "
                              "bottle, revealing its right side. The cap remains closed. Golden reflections sweep "
                              "across the glass, subtle parallax in the pale stone background. Luxury perfume ad.")
                jobs.append(dict(output=name+".mp4", source=ref, seed=29701+i,
                                 steps=16, shift=5, prompt=prompt, target=target))
            jobs.append(dict(output="shore.mp4", source=None, seed=29809, steps=20, shift=5,
                             prompt=WALK, target=[1024, 576, 121]))
            if args.count == 5:
                jobs.append(dict(output="salon.mp4", source=None, seed=29811, steps=18, shift=5,
                    prompt="A slow dolly past a cream linen sofa inside a sunlit modern beachfront villa. "
                    "The open sliding glass wall frames an infinity pool and palm trees. White plaster walls, "
                    "honey cedar ceiling slats, warm limestone floor. Delicate moving reflections. One continuous shot.",
                    target=[1024, 576, 121]))
            self.batches = [jobs]
        else:
            raise ValueError("Unknown canary")

    def reserve(self, rows, rig, count, limit):
        for tag, n in (("video29-", 25), ("video297-", 24)):
            prior = [r for r in rows if r["name"].startswith(tag)]
            assert len(prior) == n and all(r["stopped_at"] for r in prior)
        self.prior_microdollars = budget(rows, rig, count, limit)
        return sum(math.ceil(float(r["billable_seconds"]))*r["gpu_count"] for r in rows
                   if r["name"].startswith(PREFIX))


class Bridge:
    """Reconnect for safe reads and idempotent termination. Never replay a create on ambiguity."""
    def __init__(self):
        self.conn = q.ControlBridge(q.KEY, q.CONTROL)

    def request(self, method, path, **kwargs):
        retry = method == "GET" or path.endswith("/terminate")
        for attempt in range(3):
            try:
                code, payload = self.conn.request(method, path, **kwargs)
                if code < 500 or not retry or attempt == 2:
                    return code, payload
            except (OSError, RuntimeError, json.JSONDecodeError):
                if not retry or attempt == 2:
                    raise
            self.close()
            time.sleep(attempt+1)
            self.conn = q.ControlBridge(q.KEY, q.CONTROL)

    def close(self):
        try:
            self.conn.close()
        except (OSError, subprocess.TimeoutExpired):
            # This is our failed SSH client, never a remote service.
            self.conn.process.kill()
            self.conn.process.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=RATES)
    parser.add_argument("mode", choices=["paired", "stills", "campaign", "automatic", "coverage", "study"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--data", type=Path, default=Path("/mnt/data"))
    parser.add_argument("--attended-internal-trial", required=True, action="store_true")
    args = parser.parse_args()
    args.count = {"rig2": 4, "rig4": 5, "rig1": 1}[args.rig]
    args.base4080 = False
    if not __debug__:
        parser.error("Assertions required")
    os.umask(0o077)
    campaign = Trial(args)
    campaign.script(["test"] * args.count)
    args.output.mkdir(mode=0o700)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with (Path.home()/".coresome-video298.lock").open("a") as ledger, (
            Path.home()/f".coresome-video29-{args.rig}.lock").open("a") as host:
        for lock in ledger, host:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        bridge = Bridge()
        try:
            code, view = bridge.request("GET", "/api/v1/overview")
            assert code == 200 and all(i["status"] == "TERMINATED" for i in view["instances"]
                                       if i["name"].startswith(PREFIX))
            with tempfile.TemporaryDirectory() as work:
                q.run(args, bridge, Path(work), campaign)
        finally:
            bridge.close()


if __name__ == "__main__":
    main()
