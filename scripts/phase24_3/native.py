"""Private, exact-scope Studio service for a measured landscape take on idle GPUs."""
import argparse
import json
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24_2.first_light import CLIENT, EXCLUDE, PROMPT, PROBE, SCOPES, interrupted, run
from scripts.phase24_2.managed_5080 import PRIVATE, SERVER


GLIDE = (
    "A continuous forward tracking shot, skimming three metres above translucent blue tropical water "
    "at dawn. The view travels steadily parallel to an empty white sand beach on the right, "
    "passing close to distinct green coconut palm crowns in succession. The nearest palm fronds "
    "sweep backward past the right edge, white foam slides underneath and behind. Ahead, a golden "
    "sun above the far ocean horizon sends a shimmering trail over the turquoise water. "
    "A level horizon, constant direction and pace, detailed natural light, realistic travel film."
)


PASS = (
    "Photorealistic tropical travel film at first light. In one unbroken smooth aerial tracking shot the "
    "view flies forward above clear turquoise water, quickly passing a close sunlit coconut palm on "
    "the right in the foreground. Its leaves sweep out of the picture, revealing the next palm trees "
    "along a pristine white sand spit. Shallow ripples and the white edge of a small breaking wave travel "
    "beneath the viewpoint. Warm early sunlight from the left glints on the water. Wide angle, strong "
    "forward parallax, level horizon held high, steady heading toward a verdant island, realistic colors."
)


def candidate(scope, frames):
    if (scope.count, frames) not in {(4,161), (4,193), (4,241), (4,321), (5,161), (6,161), (6,241)}:
        raise ValueError("Unreviewed native candidate.")
    ada = scope.count == 4
    baseline = "targets" if ada else "blackwell"
    info = json.loads((ROOT / f"docs/evidence/phase24-2/agent-{baseline}-release.json").read_bytes())
    hashes = {Path(key).name: value for key, value in info["deployed_file_sha256"].items()
              if key.startswith("coresome/creator_") or key == "coresome/application_server.py"}
    native, output, aspect = ((672,384), (672,378), "16:9 Compact") if frames < 241 else (
        (512,288), (512,288), "16:9 Long")
    if not ada and frames < 241:
        native, output = (608,352), (608,342)
    if not ada and frames == 241:
        update = json.loads((ROOT / "docs/evidence/phase24-3/rig3-release.json").read_bytes())
        if not (update["activated"] and update["rig"] == "rig3" and update["baseline"] == info["release"]):
            raise ValueError("Check current Studio helper release.")
        hashes["application_server.py"] = update["changed_sha256"]["coresome/application_server.py"]
    seed, direction = (614275, PROMPT) if frames == 161 and scope.count != 6 else (781243, GLIDE)
    if frames >= 241:
        seed, direction = 852701, PASS
    before = "        if model == A14B:\n            presets.extend"
    after = (f"        if model == {scope.renderer!r}:\n            native = {{**native, {native!r}: ({frames},)}}\n"
             f"            presets.append(_preset({aspect!r}, 'Landscape', {native!r}, {output!r}))\n" + before)
    isolate = PRIVATE.replace('assert original["creator_studio"]["native_sizes"] == [{"size":[832,480],"frames":[49]}]',
                              'assert not any(row["size"] == list(NATIVE) and FRAMES in row["frames"] for row in original["creator_studio"]["native_sizes"])')
    check = (CLIENT.replace("127.0.0.1:8899", "127.0.0.1:8901") + PROBE
             .replace("power.draw", "power.draw,utilization.gpu").replace("[0, 0, 0]", "[0, 0, 0, 0]")
             .replace('entry["size"] == [832, 480]', 'entry["size"] == list(NATIVE)')
             .replace('"canvas": {"aspect": "16:9"}', '"canvas": {"aspect": ASPECT}')
             .replace('(832, 480, FRAMES, SEED)', '(*NATIVE, FRAMES, SEED)')
             .replace('frame.size == (832, 480)', 'frame.size == NATIVE')
             .replace('(832, 468, 16)', '(*OUTPUT, 16)')
             .replace('"native": [832,480], "encoded": [832,468]', '"native": NATIVE, "encoded": OUTPUT')
             .replace('Path("/workspace/.coresome-creator/staging")', '(root / ".coresome-creator/staging")')
             .replace('emit({"visible_gpu_ids":', 'emit({"private_managed":True,"manifest_sha256":measured_manifest,"visible_gpu_ids":'))
    values = dict(HASHES=hashes, BEFORE=before.encode(), AFTER=after.encode(),
                  SERVER=SERVER.replace("app.creator_capabilities.A14B_BLACKWELL[5]", repr(scope.renderer)),
                  RENDERER=scope.renderer, MODEL=scope.model_id, CHECK=check, NATIVE=native, OUTPUT=output,
                  ASPECT=aspect, COUNT=scope.count, FRAMES=frames, SEED=seed, PROMPT=direction,
                  EXCLUDE=EXCLUDE, DEADLINE=1750)
    script = "".join(f"{key}={value!r}\n" for key,value in values.items()) + isolate
    for program in (script, check, values["SERVER"]):
        compile(program, "<studio-qualification>", "exec")
    return script


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("t2v-4090-4", "t2v-5080-5", "t2v-5080-6"))
    parser.add_argument("frames", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    scope = SCOPES[args.scope]
    run(scope, candidate(scope, args.frames), f"native{args.frames}", 1890, args.output, campaign="phase243")
