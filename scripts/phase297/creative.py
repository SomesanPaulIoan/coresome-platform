"""Directed production takes. Separate from the blind Director reference-selection test."""
from pathlib import Path
from scripts.phase29.qualify import PROMPTS
from scripts.phase297.trials import ROOT


def sequence(t,a):
    def job(name,prompt,ref=None,steps=18,target=(1280,736,121),seed=None,**extra):
        if ref and not ref.endswith(".mp4") and ref not in t.files:
            t.ref(a,ref)
        return dict(prompt=prompt,output=name+".mp4",source=ref,steps=steps,target=list(target),
                    seed=seed if seed is not None else 297100+len(t.batches)*10+len(name)+sum(map(ord,name)),**extra)
    if a.mode in ("duet","glaze"):
        # Two complete waves. All jobs are independent, with the same portrait anchor.
        from argparse import Namespace
        from copy import copy
        groups={}
        for recipe in ("clay","memory","notes"):
            r=copy(t)
            r.batches=[]
            params=Namespace(**{**vars(a),"mode":recipe,"count":5 if recipe=="notes" else 4,
                                 "rig":"rig3" if recipe=="notes" else "rig2"})
            sequence(r,params)
            groups[recipe]=[j for batch in r.batches for j in batch]
        if a.mode=="duet":
            assert (a.rig,a.count)==("rig3",5)
            t.limit=710
            t.batches=[groups["notes"],groups["clay"][:4]+[groups["memory"][0]]]
        else:
            assert (a.rig,a.count)==("rig2",4)
            t.limit=540
            t.batches=[groups["clay"][4:],groups["memory"][1:]]
        return
    if a.mode=="cinema":
        from scripts.phase297.trials import shots
        assert (a.rig,a.count) in (("rig2",4),("rig3",5))
        t.limit=1220
        def direct(name,prompt,ref,seed,steps=20,shift=5,frames=121,width=1920,height=1088):
            return job(name,prompt,ref,steps,(width,height,frames),seed,shift=shift,
                tiles=dict(tile_x=44,tile_y=40,overlap=8,tile_t=12,overlap_t=3))
        _,asset,brief=shots()[-1]
        lane=[direct("lagoon",brief,asset,29705,16,8)]
        if a.rig=="rig2":
            lane.extend([
                direct("facade","Slow dolly towards the modern white house. The horizontal cedar screens cast fine vertical shadows. A slight breeze in the palm trees. Preserve the architecture. Single steady continuous camera move, no cuts, no people.","entrance.png",297204),
                direct("pool","Close detail shot of sun glints on gentle ripples of clear turquoise water in a tropical infinity pool. A soft out-of-focus shadow of a palm leaf moves over the water. Cinematic summer daylight. One continuous macro shot, no people.",None,297205),
                direct("dusk","The camera holds on this villa as warm reflections shimmer in the pool and palms stir in a light breeze. Soft blue hour, detailed timber screens and warm glowing glass. Very slow push in. One single unbroken shot. Unoccupied.","night.png",297206)])
        else:
            lane.extend([
                direct("canopy","Looking up through delicate curving coconut palm fronds against bright sun. Blue sky, sunlight glints softly between quivering palm leaves, cinematic close shot, organic gentle movement, low angle. Single shot.",None,297207),
                direct("curtain","A sheer white linen curtain billows softly through an open sliding glass door. Pale oak floor, reflected pool water plays on a white wall. A softly defocused garden beyond the glass. Natural late afternoon light. Slow cinematic drift, one continuous shot.",None,297208),
                direct("rooms","A very slow push in toward the entrance of the villa, palm trees gently swaying in the breeze. Beautiful glass reflections, subtle movement, stable architecture, realistic daylight. No people.","drone.png",297209),
                direct("long","Sunlight reflects in the turquoise ocean. Slow steady aerial glide revealing the sandy beach and the forested island. Real waves rolling towards the shore, one unbroken aerial shot.","Caribbean-native.png",297210,18,5,241,1280,736)])
        t.batches=[lane]
    elif a.mode in ("ten","stage10"):
        from scripts.phase297.trials import shots
        assert (a.rig,a.count)==("rig2",1)
        _,asset,brief=shots()[-1]
        t.limit=2460
        t.batches=[[job("approach10",brief,asset,16,(1920,1088,241),29705,shift=8,
            tiles=dict(tile_x=44,tile_y=40,overlap=8,tile_t=12,overlap_t=3))]]
        if a.mode=="stage10":
            t.batches[0][0].update(stream_weights=True,stream_decode=True)
    elif a.mode=="reference":
        from scripts.phase297.trials import shots
        _,asset,brief=shots()[-1]
        t.limit=540
        t.batches=[[job("lagoon",brief,asset,16,(832,480,121),29705,shift=8)]]
    elif a.mode=="clay":
        assert (a.rig,a.count) in (("rig2",4),("rig3",5),("rig1",1),("rig4",1))
        t.limit=700
        def potter(name,action,ref=None):
            return job(name,action+" Warm natural sunlight from a tall window on the left of the potter's workshop, amber and indigo palette. Observational documentary on 35mm film, real-time natural motion, very shallow focus. Continuous shot.",
                       ref,20,target=(1024,576,121))
        t.batches=[
            [potter("window","Dust motes drift in a sunbeam over a weathered wooden workbench with several off-white ceramic bowls. The camera slowly slides toward the table."),
             potter("earth","Extreme close up rotating wet dark terracotta clay on the spinning potter's wheel, a cone of glossy brown clay, concentric circular grooves, a bead of water."),
             potter("wheel","Macro side view of a pair of clay-covered fingertips pinching the rim of a single spinning terracotta bowl on a potter's wheel. The clay rotates steadily."),
             potter("look","The craftswoman in an indigo cotton apron looks down, thoughtful, still, her eyes follow the workbench, her dark hair caught by a soft breeze.","Portrait-native.png")],
            [potter("brush","Close-up, the tip of a wide paintbrush moves across a pale ceramic bowl, drawing a vivid cobalt blue brushstroke on the rounded surface."),
             potter("kiln","A view through the small opening of the brick pottery kiln, golden flames flicker around orange glowing cups, subtle heat shimmer. Close-up."),
             potter("bowl","One beautiful handmade pale stoneware bowl with a distinctive cobalt blue glaze on the rim on an old wooden table. Close detail, slow dolly in. Side view. The whole ceramic bowl stays in frame."),
             potter("smile","She exhales and raises her eyes with a slight smile, in a blue work apron, natural skin, eyes focused on the camera. Slow, quiet dolly in.","Portrait-native.png")]]
        if a.count==1:
            t.batches=[[j] for group in t.batches for j in group]
            t.limit=2200
    elif a.mode=="refine":
        from scripts.phase297.trials import shots
        assert a.count==1
        _,asset,brief=shots()[-1]
        t.add(a.data/"phase297/rig2-matched/lagoon.mp4","base.mp4")
        t.limit=1170
        t.batches=[
            [job("lagoon",brief,asset,16,(832,480,121),29705,shift=8)],
            [job("refined",brief,asset,9,(1920,1088,121),29705,shift=8,denoise=.32,refine="base.mp4",
                 tiles=dict(tile_x=44,tile_y=40,overlap=8,tile_t=12,overlap_t=3))]]
    elif a.mode=="scent":
        assert a.count==5
        t.limit=730
        def amber(name,action,ref=None,**opts):
            return job(name,action+" Minimal, warm natural sunlight. Cream and amber palette, macro 100 mm lens, shallow depth of field, ultra slow motion, luxury fragrance commercial, single continuous shot.",
                       ref,18,target=(736,1280,121),**opts)
        t.batches=[[
            amber("citrus","Extreme macro of a glistening fresh orange peel, tiny droplets of oil erupt into the golden light. Warm translucent amber backlight, dark shadows."),
            amber("jasmine","Macro of one exquisite white jasmine blossom, brilliant soft white petals in a light breeze against a warm creamy backdrop. Slow focus pull."),
            amber("resin","Extreme macro, one droplet of warm translucent golden honey falls into a pool of liquid amber creating a circular ripple, caustic reflections."),
            amber("glint","Grazing sunlight moves gently across a stationary, sealed perfume bottle and catches its brushed copper cap. Camera slides very slowly to the left. No hands, no humans.","Perfume-native.png"),
            amber("shadow","A delicate leafy shadow falls on the wall behind the single unmoving perfume bottle with a copper cap, soft breeze, essence of golden hour, static camera. No person.","Perfume-native.png")]]
    elif a.mode=="notes":
        assert a.count in (1,5)
        t.limit=650 if a.count==5 else 1850
        def fragrance(name,subject,ref=None):
            return job(name,subject+" Real time gentle motion. Deep focus. Crisp, sharp textures. "
                       "Shafts of late afternoon sun, warm cream studio background, luxury fragrance commercial. No cuts.",
                       ref,20,target=(736,1280,121),shift=5)
        t.batches=[[
            fragrance("fruit","Still life. One fresh, bright orange cut in half on a warm travertine table. A dark green leaf moves in the sunlight as the camera travels past. The whole sliced orange is in the frame and stays sharp."),
            fragrance("petals","A branch of white jasmine flowers moving in the breeze, green leaves. Mid shot, a few white blossoms, pale apricot wall in the background. The camera glides to the right."),
            fragrance("silk","Sunlit folds of translucent bronze silk float in a gentle breeze, casting moving shadows on cream stone. A fluid play of light and shadow."),
            fragrance("pulse","Close shot of a woman's bare wrist and hand turning palm up slowly in warm light. Soft shadows of leaves move across her forearm and wrist, beige plaster wall. No jewellery."),
            fragrance("glass","Slow dolly towards the amber perfume bottle, a bar of sunlight moves softly across the glass. The copper cap stays on. No hands.","Perfume-native.png")]]
        if a.count==1:
            t.batches=[[j] for j in t.batches[0]]
    elif a.mode=="history":
        assert a.count==1
        t.limit=550
        t.add(a.data/"phase297/rig2-matched/lagoon.mp4","lead.mp4")
        for history in (1,9):
            t.batches.append([job("tail-"+str(history),"Smooth drone flight over the turquoise water toward a white sand beach and forested headland. Waves roll up on the beach. The camera descends as it flies forward.",
                "lead.mp4",16,(832,480,121),29705,shift=8,overlap=history)])
    elif a.mode=="memory":
        assert a.count in (1,4)
        t.limit=420 if a.count==4 else 990
        def detail(name,subject,ref=None):
            return job(name,subject+" Morning light through the window of a potter's workshop, vintage oak and deep cobalt blue. Quiet documentary on 35mm film, a single gentle continuous shot.",
                       ref,20,target=(1024,576,121),shift=5)
        t.batches=[[
            detail("morning","A white linen curtain and dust in the early light. Near a sunlit window, a small handmade ceramic bowl with an uneven cobalt blue rim. The camera slowly approaches the simple blue and white bowl."),
            detail("rim","Macro shot of the slightly uneven cobalt blue rim of a single handmade white ceramic bowl sitting on a rough workbench. The camera follows the curve of the rim, shifting reflections of sunlight."),
            detail("recall","The woman in an indigo apron closes her eyes for a moment, a hint of a smile, her head bowed. Breeze through her hair, steady camera.","Portrait-native.png"),
            detail("water","A drop of water falls from a wet finger into a weathered clay pot filled with muddy water. Low angle macro shot of concentric ripples. Reflections, water, clay.")]]
        if a.count==1:
            t.batches=[[j] for j in t.batches[0]]
    elif a.mode=="controls":
        assert a.count==1
        t.limit=960
        t.add(ROOT/"web/public/studio282/villa-680.webp","villa.webp")
        for sec,steps,shift in [(5,8,8),(5,24,8),(5,24,5),(10,24,5),(20,8,5)]:
            j=job(f"control-{sec}-{steps}-{shift}",PROMPTS[0][1],"villa.webp",steps,(512,288,sec*24+1),29000,shift=shift)
            t.batches.append([j])
    elif a.mode=="detail":
        assert a.count==1
        t.limit=690
        t.batches=[[job("large","A gentle camera push towards the swimming pool, blue water sparkling in sunlight. The white modern building stays still in the background. Continuous single shot, no people.","drone.png",18,(1920,1088,49),shift=5)]]
    else:
        raise ValueError("Unknown scene")
