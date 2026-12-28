"""Read-only acceptance checks on files downloaded by the production browser journey."""
import argparse
import hashlib
import json
from pathlib import Path
import wave

import av
import numpy as np


def score(path):
    with wave.open(str(path)) as f:
        assert (f.getframerate(), f.getsampwidth(), f.getnchannels()) == (48000, 2, 2)
        samples = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, 2) / 32768
    assert np.abs(samples).max() < 1 and np.mean(samples**2) > 1e-6
    return samples


def decode(path, export):
    frames, changes, last, black_tail = 0, [], None, 0
    with av.open(str(path)) as c:
        v = c.streams.video[0]
        fps = float(v.average_rate)
        assert v.codec_context.name == "h264"
        if export:
            assert len(c.streams.audio) == 1
            assert (v.width, v.height, fps) == (1920, 1080, 24)
        else:
            assert (v.width, v.height) == (832, 468) and fps in (16, 24)
        for frame in c.decode(video=0):
            assert frame.pts*frame.time_base*v.average_rate == frames
            luma = frame.reformat(width=160, height=90, format="gray").to_ndarray().astype(float)
            black_tail = black_tail + 1 if not np.any(luma) else 0
            if last is not None:
                changes.append(float(np.abs(luma-last).mean()))
            else:
                first = luma
            last = luma
            frames += 1
        assert frames >= 2 and max(changes) > 0
        if not export:
            assert frames == 49 and min(changes) > 0
        info = dict(width=v.width, height=v.height, fps=fps, frames=frames, seconds=frames/fps,
                    mean_luma_change=float(np.mean(changes)), identical_pairs=changes.count(0.0),
                    trailing_black_frames=black_tail)
        return info, first, last


def mix(path, report):
    with av.open(str(path)) as c:
        a = c.streams.audio[0]
        assert a.codec_context.name == "aac" and a.rate == 48000
        chunks = []
        total = 0
        for frame in c.decode(audio=0):
            assert frame.pts*frame.time_base*a.rate == total
            chunks.append(frame.to_ndarray().T)
            total += frame.samples
        data = np.concatenate(chunks)
    assert data.shape == (total, 2)
    drift = total / 48000 - report["seconds"]
    assert abs(drift) <= 1 / report["fps"] + 1024 / 48000
    peak = float(np.abs(data).max())
    assert peak < 1 and np.isfinite(data).all() and np.mean(data**2) > 1e-6
    return dict(audio_seconds=total/48000, decoded_end_delta_ms=drift*1000, peak=peak,
                rms=float(np.sqrt(np.mean(data**2))), stereo=bool(np.any(data[:,0] != data[:,1]))), data


def verify(folder):
    receipt = json.loads((folder/"receipt.json").read_bytes())
    assert receipt["production"] and receipt["signed"] and receipt["launches"] == 1
    names, tracks, previous, results = set(), {}, None, {}
    for job in receipt["jobs"]:
        name = job["file"]
        assert Path(name).name == name and name not in names
        names.add(name)
        path = folder / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == job["sha256"]
        if name.endswith(".wav"):
            tracks[name] = score(path)
            results[name] = dict(seconds=len(tracks[name])/48000)
            continue
        final = name in ("First-Light.mp4", "Film.mp4")
        item, first, end = decode(path, final)
        assert job["output_frames"] == item["frames"]
        if job["conditioned"]:
            assert previous is not None
            item["handoff_mean_luma_delta"] = float(np.abs(previous-first).mean())
        if final:
            stats, data = mix(path, item)
            item.update(stats)
            if receipt.get("mode") == "recovery":
                # The four-GPU cancellation test uses a 16 fps project. Its two
                # 49/24 s takes occupy 33 frames each, less one trimmed frame
                # and a four-frame dissolve. Surf continues to frame 76.
                picture_end = round((2 * round(49 * 16 / 24) - 1 - 4) * 24 / 16)
                assert item["frames"] == 76 * 24 // 16 == 114
                assert item["trailing_black_frames"] == item["frames"] - picture_end == 22
                assert item["identical_pairs"] == item["trailing_black_frames"] - 1
                tail = data[picture_end*2000:item["frames"]*2000]
                assert np.max(np.abs(tail)) > .0001
                item["audio_only_tail_verified"] = True
            else:
                assert item["identical_pairs"] == item["trailing_black_frames"] == 0
            if receipt.get("mode","founder") in ("founder", "summit", "tide"):
                tide = receipt.get("mode") == "tide"
                low, high = (20, 30) if tide else (30, 60)
                assert low <= item["seconds"] <= high and len(names) >= 6
                # Check that each independently generated signal is in the delivered mix
                # at its edited source offset. Skip fade boundaries and AAC padding.
                for source, trim in (("score.wav", 1 if tide else 3), ("surf.wav", 0)):
                    reference = tracks[source][trim*48000:][:len(data)]
                    audio = data[:len(reference)]
                    r = float(np.corrcoef(reference[96000:-144000].ravel(), audio[96000:-144000].ravel())[0,1])
                    item[source+"_correlation"] = r
                    assert r > .025, "Verify timeline placement of "+source
        previous = end
        results[name] = item
    assert receipt["final_export"] and {"score.wav", "surf.wav"} <= names and len(names & {"Film.mp4", "First-Light.mp4"}) == 1
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
