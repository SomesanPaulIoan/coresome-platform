"""One-way scene memory for a private experiment. Keep the clean prefix out of delivered time."""
import hashlib
from scripts.phase2912 import lanes
from scripts.phase299.trials import shot
from scripts.phase29audit.cases import replace,read


def anchor_worker(raw):
    source=lanes.worker(raw).decode()
    source=replace(source,'    goal = None','''    if number==0:
        assert settings["source"] and not overlap
        cache["initial"]=latent["samples"][:,:,:1].detach().float().cpu().contiguous().clone()
        cache["initial_sha"]=hashlib.sha256(cache["initial"].numpy().tobytes()).hexdigest()
    prepend=bool(number and settings["persistent"])
    if prepend:
        assert inherited and not settings.get("destination") and not settings.get("refine")
        # A non-delivery token. Clean, masked, and visible to all diffusion steps.
        lat=latent["samples"]
        mask=latent["noise_mask"]
        latent["samples"]=torch.cat((cache["initial"].to(lat),lat),dim=2)
        latent["noise_mask"]=torch.cat((torch.zeros_like(mask[:,:,:1]),mask),dim=2)
        assert not latent["noise_mask"][:,:,:6].any() and latent["noise_mask"][:,:,6:].all()
    goal = None''')
    source=replace(source,'    if settings.get("release_denoiser"):', '''    context_grid=list(samples.shape)
    if prepend:
        samples=samples[:,:,1:].contiguous()
    assert samples.shape[2]==(length-1)//4+1
    if settings.get("release_denoiser"):''')
    source=replace(source,'return dict(destination_sha256=goal,','''return dict(initial_sha=cache["initial_sha"],fixed_prefix=prepend,
                context_grid=context_grid,destination_sha256=goal,''')
    compile(source,"memory.py","exec")
    return source.encode()


def sequence(label,image,seed,prompts,persistent=True,steps=26):
    if len(prompts)!=6 or not image.endswith(".png") or any(not p.strip() for p in prompts):
        raise ValueError("Six unique intervals and an origin required")
    result=[]
    for i,text in enumerate(prompts):
        source=result[-1]["output"] if i else image
        item=shot(label+str(i),text,source,seed+i,steps=steps,frames=137 if i else 121,
                  worker="memory.py",overlap=17 if i else 0,carry=bool(i),persistent=persistent,
                  release_denoiser=i==5)
        item["target"][:2]=[1280,736]
        result.append(item)
    return result


CAST="Three adult friends on wet sand, brunette in emerald silk on the left, blonde in white linen at center and redhead in burgundy on the right. "
MOVES=[
    CAST+"A wide full-body tracking shot. The camera rolls backwards at walking pace. The brunette strides forward first, the blonde lags half a step before smiling towards her. The redhead strolls with shorter steps. Weight shifts naturally from heel to toe, arms swing freely against the breeze.",
    CAST+"The smooth backward tracking continues. The blonde glances left then ahead as the redhead brushes a stray lock of hair behind her ear. Each walks at her own rhythm. Feet push off leaving prints, hems flutter. A wave reaches the shore.",
    CAST+"The women gradually ease their walking pace. Their feet keep moving forward. The camera backs a little faster, smoothly curving towards the water on the right. The group moves to the left third of the picture as more coastline comes into view.",
    "The camera pans steadily right towards open water as the same three women in green, white and burgundy walk straight past on the left. Their strides continue, bodies pass through the left border one at a time. Sunlight on the breakers fills most of the picture.",
    "The camera keeps turning right following a low wave across the wet beach. A last edge of burgundy silk and its moving shadow pass out across the extreme left edge. The camera travels away over the unoccupied shoreline towards open turquoise water.",
    "A continuous wide view of the empty shore. The rightward pan coasts gently to rest on the sunlit water and open horizon as successive small waves roll onto the vacant beach, leaving delicate threads of receding foam.",
]
TOUR=[
    "The camera dollies along the long edge of the pool toward the limestone villa. Water rolls in the foreground.",
    "The camera slides right in a broad arc. The nearest pool corner moves left faster than the white wall behind it.",
    "The camera floats up one metre to look through the open glazed living room doors. Keep the roof line straight.",
    "The camera advances toward the threshold. Warm wooden shutters and their sharp shadows pass close by.",
    "The camera glides to the right past the doorway, exposing the long glass facade and its moving sea reflection.",
    "The camera cranes gently upward and back, looking down across the terrace and pool to the sea.",
]
DRIVE=[
    "Low front quarter tracking shot, staying level with the fastback. Tyres gripping the asphalt, chrome catches morning light.",
    "Driving along the curve above the sea. Camera drifts left, revealing the length of the driver's door.",
    "Side tracking shot at wheel height. Wheel hubs stay centered, spokes blur as road lines pass rapidly under the car.",
    "The camera falls behind slightly. We see the rear wheel arch and the reflection of the cliff running along the paint.",
    "The coupe accelerates into a sweeping bend. Camera cranes above and falls further behind, revealing more of the road.",
    "The camera holds on the sweeping coast road while the fastback drives away towards the headland.",
]
ORBIT=[
    "The camera arcs right. The right edge of the bottle emerges. A reflected white light travels across the cap.",
    "Orbit slowly around the right shoulder. A narrow rim light refracts through the base. Dark liquid stays level.",
    "Continue around the far bevel. The moving highlight crosses the heavy blue glass. The basalt base stays still.",
    "The camera dips just below the cap. A soft strip of light moves along the bottle and pools in the glass corners.",
    "The camera travels backwards revealing the stone plinth as the highlights roll across the glass.",
    "Ease to a centered hero view. The light softens to a thin stripe along the silver cap and deep blue bottle.",
]


def plan(t,a):
    folder=a.data/"phase2912/rig2-stills"
    parent=read(folder/"trial.json")
    assert parent["mining_restored"] and parent["closed_intervals"]==1 and not parent["guard"]
    raw=["cast0.png","house1.png","car0.png","glass0.png"]
    for file in raw:
        t.add(folder/file)
        assert hashlib.sha256(t.files[file]).hexdigest()==parent["artifacts"][file]
    def style(prompts,note):
        return [s+" "+note for s in prompts]
    jobs=[sequence("shore",raw[0],31100,MOVES),
          sequence("coast",raw[0],31100,MOVES,False),
          sequence("tour",raw[1],31200,style(TOUR,"One uninterrupted stabilized real estate film. Same stone facade, stairs, cypress and narrow pool in clear sun.")),
          sequence("drive",raw[2],31300,style(DRIVE,"One forest green vintage fastback coupe at speed. Continuous realistic coastal driving shot, same car and road."))]
    if a.count==5:
        jobs.append(sequence("orbit",raw[3],31400,style(ORBIT,"One stationary rectangular blue perfume flacon with ribbed silver cap on a black plinth.")))
    lanes.schedule(t,jobs)
    t.files["memory.py"]=anchor_worker(t.files["wan.py"])
    t.limit=4050 if a.count==4 else 4950
