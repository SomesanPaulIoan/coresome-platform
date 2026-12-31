"""A fixed guided storyboard for matched private production trials."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Beat:
    source: str
    direction: str
    follow: str


# An approved camera path per independent scene. A second take always inherits its own parent's last frame.
STORY = (
    Beat("alpine.webp", "At first light a slow aerial glide above the alpine ridge, thin clouds moving in the valley.",
         "Hold the forward glide. Warm sunrise brightens the peaks as the mist slips away."),
    Beat("lucerne.webp", "Morning on the lake. Drift slowly across the water. Glints of sunlight dance on gentle ripples.",
         "Continue moving slowly over the ripples. Sunlight reflects on the water in the foreground."),
    Beat("caribbean.webp", "Overhead aerial glide along a tropical shoreline, translucent turquoise waves curl against pale sand.",
         "Follow the same shoreline as a delicate wave recedes. Keep the altitude and heading."),
    Beat("villa.webp", "A gentle dolly in toward a sunlit stone villa by the pool, moving reflections on the glass terrace.",
         "Continue approaching the terrace in a single motion, ripples in the pool and soft evening shadows."),
    Beat("night.png", "Dusk falls over a tropical villa, warm light glows through the windows. The camera pushes in slowly.",
         "Maintain the exact house and lighting. Palm fronds sway lightly, the windows glow amber."),
    Beat("ambre.webp", "A hero closeup of a single amber perfume bottle. One narrow ribbon of golden light moves across the glass.",
         "Hold the same bottle perfectly still as the highlight travels slowly over the cap and settles. Elegant final packshot."),
)


def programme(count):
    if count not in (4,5):
        raise ValueError("This comparison uses the two Pro targets.")
    waves = []
    for part in ("a","b"):
        jobs = []
        for n,beat in enumerate(STORY,1):
            parent = f"{n:02}-a.mp4"
            jobs.append(dict(output=f"{n:02}-{part}.mp4",source=beat.source if part=="a" else parent+".png",
                             prompt=(beat.direction if part=="a" else beat.follow)+
                             " Cinematic fragrance commercial, clear detail, natural motion, stable composition, one unbroken shot.",
                             target=[832,480,121],steps=12,seed=29100+2*n+int(part=="b")))
        waves.extend(jobs[i:i+count] for i in range(0,len(jobs),count))
    return waves
