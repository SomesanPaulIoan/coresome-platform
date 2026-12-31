"""Private brief-to-shot study. Model prose never supplies files, seeds or commands."""
BRIEF = ("Make a 60-second cinematic ad for Ember, a small glassworks. Follow orange molten glass "
         "from inside the furnace, through shaping a glowing sphere on a blowpipe, to a finished "
         "handblown amber glass globe lit by morning sunlight in the workshop. No people or text. "
         "Music: original minimalist electronic pulse with resonant struck glass, a deep analog "
         "bass, delicate ticking percussion and a luminous sustained ending.")
CUES = [
    ("road", "High energy cinematic electronic driving score, propulsive dry live drums, sharply syncopated analog bass, warm arpeggiated synths, abrupt rhythmic break into an expansive final chord. Instrumental.", 30260, 33, 120),
    ("silk", "Instrumental tropical deep house with a rolling electric bass, crisp swung shaker, plucked kalimba, bright piano chords and a confident four on the floor kick. Close on a complete phrase.", 30261, 32, 120),
    ("mineral", "Elegant instrumental luxury campaign. A sparse metallic pluck, bowed vibraphone and a deep sub bass swell, then a short clear crystalline resolution.", 30262, 24, 96),
    ("limestone", "Instrumental neoclassical strings and warm minimalist piano with a light balearic percussion pulse. Sunlit and spacious, rising to one luminous held final chord.", 30263, 40, 96),
]


def storyboard(brief, beats):
    visual, sep, music = brief.partition("Music:")
    if not sep or not music.strip() or not visual.strip() or not isinstance(beats, list) or len(beats) != 3:
        raise ValueError("Check brief and three-act plan")
    shots = []
    for act, beat in enumerate(beats):
        if not isinstance(beat, dict) or set(beat) != {"title", "visual_prompt", "camera"} or any(
                not isinstance(v, str) or not 1 <= len(v.strip()) <= 500 for v in beat.values()):
            raise ValueError("Incomplete act")
        for lens in ("Wide establishing view, dolly forward past foreground details.",
                     "Extreme macro, locked lens. Emphasize surface movement and light.",
                     "Medium side angle, smooth lateral track to the right.",
                     "Tight low angle. A slow physical arc reveals the far edge.",
                     "Pull back to reveal the environment." if act < 2 else "Hero still life. Sunlight sweeps across the finished object."):
            shots.append(dict(act=act, title=beat["title"], camera=lens,
                              prompt=f'{lens} {beat["visual_prompt"]} {beat["camera"]} '
                                     "One continuous photorealistic shot, amber and charcoal palette, "
                                     "natural optical depth of field, no captions. " + visual.strip()))
    return dict(shots=shots, music=music.strip(), seconds=60, fps=24, frames_per_cut=96)


def prepare(params, batches, report, artifact, check):
    from creator_storyboard_cpu import propose
    import score
    brief = params["brief"]
    report.update(brief=brief, drafts=[])
    for retry in (False, True):
        check()
        beats = propose(brief.partition("Music:")[0], 3, retry)
        report["drafts"].append(beats)
        try:
            plan = storyboard(brief, beats)
        except ValueError:
            continue
        report.update(plan=plan)
        break
    params["cues"] = [("ember", brief.partition("Music:")[2].strip(), 30264, 60, 120)] + CUES
    return score.prepare(params, [], report, artifact, check)
