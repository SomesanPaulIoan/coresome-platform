"""Original editorial briefs. The character studies are fictional adults."""

MIRA = (
    "Editorial portrait photograph of a fictional 32 year old woman, Mira. Angular oval face, olive skin "
    "with light freckles over the nose, dark amber almond eyes, very short blunt ink black bob with cropped fringe, "
    "one sculptural brushed gold hoop on each ear. Ivory linen open collar blouse. Looking directly at camera "
    "with a calm, self assured expression. Head and shoulders, warm grey plaster backdrop, soft side light, 85mm, "
    "subtle film grain, richly detailed natural skin."
)
VILLA = (
    "Architectural photograph of a single spectacular two storey modern Mediterranean villa in Marbella, "
    "rectilinear cantilevered white limestone upper floor with a huge circular opening, tall vertical walnut louvers "
    "on the right, two storey glass salon, olive tree on the left, long turquoise infinity pool, distant blue sea. "
    "Wide rear three quarter view from the pool terrace, warm morning light, precise straight lines, full building in frame."
)
AUTO = (
    "Automotive editorial photograph of a single original sports coupe, compact mid engine silhouette with a sweeping "
    "black glass canopy, metallic persimmon orange paint, two delicate horizontal ice white LED strips, deep scalloped "
    "side vents, silver turbine rims. Low front three quarter view, full car on pale concrete, empty brutalist coastal "
    "promenade in Spain in long evening shadows. No badges, no text."
)
SCENT = (
    "Luxury still life, one heavy emerald green translucent glass perfume bottle, squat wide rectangular shape with "
    "rounded shoulders, thick clear glass base, oversized satin brass sphere cap. Small gold lettering 'NARA' centered "
    "on the front. Centered upright on warm travertine against ochre plaster. Hard sunlight from the left, luminous "
    "green caustics, graphic shadow, analogue product photograph, nothing else."
)
LEO = (
    "Editorial studio photo of a fictional 36 year old man with a strong square jaw, warm brown skin, short curly "
    "black hair and a neat short beard, wearing a dark navy linen shirt. Neutral expression, light warm grey wall, "
    "sunlight, shoulders and head, front view."
)


def anchors():
    return [
        {"name": name + str(i), "prompt": prompt, "seed": 41000 + 10 * j + i}
        for j, (name, prompt, n) in enumerate(
            [
                ("mira", MIRA, 4),
                ("casa", VILLA, 3),
                ("sol", AUTO, 3),
                ("nara", SCENT, 3),
                ("leo", LEO, 2),
            ]
        )
        for i in range(n)
    ]


# Frozen only after visual review of all fifteen originals.
PICKS = {
    "Mira": (
        "Character",
        "mira0",
        "93c52988475f569f7f45e9ea97eac200a3445de6c6dbf82d47948491237a00ea",
    ),
    "Leo": (
        "Character",
        "leo1",
        "f01e095b0ab6c0c397ce3627c0cd594b1a7980d1a546b8743c907457f9336fbb",
    ),
    "CasaMarea": (
        "Property",
        "casa1",
        "14ad4e5219c8d7b5eeae013a773b00770d29442062e110a98f9575bd74b24704",
    ),
    "Sol": (
        "Vehicle",
        "sol1",
        "5faa523be785e133a09f120e520a8746a366a0003074f2a809e8fd1813e2e63e",
    ),
    "Nara": (
        "Product",
        "nara0",
        "4a84070b30219f7b26cf9cda99bc25b6c06a1eef57b1712fd9b56e6f93480c26",
    ),
}


def campaign():
    cases = []

    def group(prefix, subject, views):
        for i, view in enumerate(views):
            cases.append(
                {
                    "name": f"{prefix}{i:02}",
                    "prompt": subject + " " + view,
                    "seed": 42000 + len(cases),
                }
            )

    group(
        "A",
        "Photograph of the exact same adult woman @Mira. Preserve her facial features and freckles.",
        [
            "Full length in a flowing ivory silk dress, walking the harbour in Monaco at sunset, cinematic wide frame.",
            "Navy tailored suit in a glass boardroom, natural morning light, confident smile.",
            "On a windy beach in a striped linen shirt, white trousers, sea spray, wide-angle fashion editorial.",
            "Turn her to face left in strict side profile against pale grey. Neutral expression.",
            "Strict right profile, neutral studio lighting and expression.",
            "Three quarter portrait at 45 degrees wearing a dark red evening gown and ruby earrings.",
            "Change just her hair into long copper curls. Keep the same clothes, pose, wall and eyes.",
            "Keep her face and pose, replace blouse with a black velvet high neck jacket, remove earrings.",
            "Rainy Paris street at night, red trench coat, translucent umbrella, neon bokeh, cinematic still.",
            "Seated laughing on an outdoor cafe terrace, casual denim, green awning, candid 35mm film.",
            "View from behind, full body in an emerald gown walking up stone steps.",
            "Relaxed neutral standing pose in a cream tailored trouser suit, full length on warm grey seamless paper.",
            "Tight close up, laughing with closed eyes, warm rim light, monochrome editorial.",
            "A short platinum pixie crop, natural skin and soft grey blazer, studio portrait.",
        ],
    )
    group(
        "C",
        "Show the same Marbella villa @CasaMarea. Retain the white cantilever, circular opening and walnut slats.",
        [
            "Photograph the other facade, front entrance from the street, oak pivot door and gravel drive.",
            "Night photograph from the original pool viewpoint. Warm lights inside, dark blue sky, pool lit from below.",
            "Left elevation from the olive garden, low camera looking along the wall, strong diagonal perspective.",
            "From the right side garden looking back along the narrow facade with wooden screens.",
            "High drone photograph looking steeply down at the roof and the pool, sea beyond.",
            "Golden hour from the waterline in the pool, pink skies and reflections.",
            "Move the camera INSIDE the double height living room, facing the sea through glass. Beige sectional, oak, limestone.",
            "Interior photograph of that living room facing inward, ivory sofa, tall walnut wall, fireplace and stone floor.",
            "Interior kitchen at the oak island, ivory cabinets, travertine, sliding glass door to terrace, pendant lights.",
            "Inside, a warm minimalist kitchen seen from the opposite corner, replace the marble floor with oak planks.",
            "Inside the master bedroom looking out to sea, linen bed, walnut wall, olive green cushions.",
            "Inside a spa bathroom. Travertine floor, round skylight, stone tub overlooking an olive tree.",
            "Inside the home cinema, deep blue velvet seats in two rows, walnut acoustic walls and wide blank screen.",
            "Inside the gym looking out to the garden through glazing, oak bars, weights and exercise bike.",
            "Interior garage with polished concrete, oak storage wall and strip lighting. Empty.",
            "Dining room interior with a long walnut table, eight woven chairs, large pendant and a glimpse of the terrace.",
        ],
    )
    group(
        "D",
        "Photograph the very same orange sports coupe @Sol. Keep its silhouette, wheel design and trim.",
        [
            "Perfectly straight front view, centered on an empty road in the mountains.",
            "Strict side profile against a plain dark studio backdrop with a soft rim light.",
            "Rear three quarter tracking view at dusk on the coast road.",
            "From the driver's seat, black leather cockpit, orange stitching and sea ahead.",
            "Extreme macro photograph of its silver front wheel, orange fender, textured asphalt.",
            "Change only the paint to metallic petrol blue in this exact photograph.",
            "Dynamic front three quarter tracking shot in a tunnel with ribbons of amber light.",
        ],
    )
    group(
        "E",
        "Keep the exact @Nara perfume bottle, emerald glass, brass sphere and NARA lettering. Replace the set.",
        [
            "Dark wet basalt plinth, sea spray against a black background, hard rim light.",
            "Floating on a wave of ivory silk, warm backlight.",
            "On a mirror in an olive grove, dappled sun and olive leaves.",
            "Minimal white high key studio, soft shadow, front elevation.",
            "Surrounded by orange slices and sparkling drops, midday daylight, top view.",
            "Night shot, indigo velvet background, narrow gold spotlight.",
            "On a sandy beach in a shallow pool of crystal clear water, sun caustics.",
            "A close up three quarter perspective on brushed brass with a diagonal reflection.",
            "On a warm red lacquer shelf with a hard flash, contemporary editorial.",
            "On an icy white glass plinth surrounded by fog, emerald backlight.",
            "Surrounded by dark green leaves, soft dew and fragrant white flowers.",
        ],
    )
    group(
        "F",
        "Create one photoreal editorial photograph.",
        [
            "@Mira on the LEFT in white and @Leo on the RIGHT in navy having dinner on the terrace of @CasaMarea.",
            "@Leo on the LEFT in a black blazer and @Mira on the RIGHT in a red dress in a Madrid cafe.",
            "@Mira holding the small @Nara bottle near her face in a luxury cosmetics advertisement.",
            "@Mira in cream linen beside the orange @Sol coupe at the entrance of @CasaMarea.",
            "@Sol parked beside @CasaMarea at dusk, reflections of the pool on the orange bodywork.",
            "@Mira in an ivory dress holding @Nara perfume beside the orange @Sol outside @CasaMarea.",
        ],
    )
    return cases


def controls():
    shots = campaign()
    return [shots[i] for i in (0, 6, 15, 20, 32, 38, 48, 49, 50, 53)]


ROOMS = {
    "Salon": "double height lounge with an ivory sectional facing a walnut fireplace, mezzanine with circular opening above and glass doors on the south wall",
    "Kitchen": "kitchen with a long vein-cut travertine island, three copper pendant lights, warm oak cabinetry and an olive grove through the corner window",
    "Dining": "dining room with a long oval oak table for eight, woven chairs, one sculptural pendant, large sliding doors onto the pool terrace",
    "Suite": "upstairs master bedroom with low linen platform bed and an enormous circular ocean-facing window cut into the white wall",
    "Spa": "generous bathing suite with a freestanding limestone tub, skylight, walk-in shower and a single olive tree in a walled courtyard",
    "Cinema": "windowless screening room, six deep blue velvet seats in two rows, ribbed walnut walls and warm recessed lighting, blank widescreen",
    "Gym": "sunlit private gym with weights, oak wall bars, a sleek stationary bike, floor to ceiling glass toward a Mediterranean garden",
    "Office": "home office with built-in walnut bookcase and desk, leather chair and a view over the Mediterranean through a round window",
    "Garage": "clean two-car garage interior with polished concrete, strip lighting and oak storage cabinets, no cars",
}


def interiors():
    start = (
        "Editorial architectural interior photo, photographed from inside a single room of Casa Marea in Marbella. "
        "Contemporary Mediterranean minimalism, ivory limestone walls, warm walnut slats, honed cream travertine, "
        "recessed bronze window frames. Eye level wide angle, straight verticals, soft coastal light. "
    )
    return [
        {"name": "Room" + name, "prompt": start + detail, "seed": 43000 + i}
        for i, (name, detail) in enumerate(ROOMS.items())
    ]


ROOM_PICKS = {
    "Salon": (
        "Interior",
        "RoomSalon",
        "54b7fd645d39c6d525544ebb453e9ee2841bc192439a91c5609675d3c8930570",
    ),
    "Kitchen": (
        "Interior",
        "RoomKitchen",
        "82629302d6bc04f3698720ff4c31f41c5d0a3b7c8a01e408591835cd6943ff05",
    ),
    "Dining": (
        "Interior",
        "RoomDining",
        "19be5283533594cd4a8cc9f1d0da474d10f8f0fc12c6e2451dc04abe2eada3d9",
    ),
    "Suite": (
        "Interior",
        "RoomSuite",
        "1a576ce0c0def5eacfc5f8a57a8fc743ee0092ec363840230b1986b97d98ac2c",
    ),
    "Spa": (
        "Interior",
        "RoomSpa",
        "cc322056b1f2d5d4b90cb10ea3a5d013f4a5e6adc528709ba380dad77637c78f",
    ),
    "Gym": (
        "Interior",
        "RoomGym",
        "d7941042e648d51a33eeb26c3ae927a709a4828cf4c1fd7e88c5fa5ba7ab88a7",
    ),
    "Office": (
        "Interior",
        "RoomOffice",
        "e3bdb983dad629e98e7112e117b728062d9e47513889eb679f9e4adf092f7d9b",
    ),
}


def room_edits():
    return [
        {
            "name": "View" + name + str(i),
            "prompt": "Photograph the exact same interior @" + name + ". " + prompt,
            "seed": 43100 + 10 * j + i,
        }
        for j, name in enumerate(("Kitchen", "Salon", "Suite", "Dining"))
        for i, prompt in enumerate(
            (
                "Move the camera to the opposite corner of the room looking back. Preserve the existing furniture, windows and materials.",
                "Change only the floor to honey oak planks and relight at dusk with warm lamps. Keep the camera and furniture fixed.",
            )
        )
    ]


# Manually inspected fictional studies, never promoted from the queue.
MIRA_PROFILES = {
    "A03": "288da4298a69dae635890d2e214e4d1d9b3c97752cba906558a2e8ddba8ab198",
    "A04": "fba5fe024685aa2fdab57962e7c5019e6ea887e776bc1addb203f3ba810ea972",
}


def studies():
    scenes = [
        "Early morning photograph of an empty Mediterranean beachfront restaurant in Marbella, sculpted white plaster arches, seafoam tile floor, a deep green banquette and orange trees. Wide establishing shot towards the sea, no people.",
        "Quiet indoor photography studio with curved ochre plaster walls, late afternoon window light through tall horizontal blinds, a plinth made of dark travertine, empty set, no people.",
        "Deserted coastal road at dawn near Marbella, white limestone retaining wall with three monumental curved cutouts framing distant orange cliffs over deep blue sea. Negative space on the left. Editorial automotive location.",
    ]
    cases = [
        {"name": "Set" + str(i), "prompt": prompt, "seed": 46000 + i}
        for i, prompt in enumerate(scenes)
    ]
    for i, brief in enumerate(
        [
            "Smiling naturally on a sunny terrace with the sea behind her, 45 degree head angle, short black bob, loose white shirt.",
            "Close-up high fashion campaign photograph in profile looking to the right, a sculptural golden earring, velvet midnight blue dress, deep red studio background.",
            "A tired expression, platinum pixie cut, oversized brown raincoat on the windy streets of Madrid, candid portrait.",
        ]
    ):
        for count in (1, 2, 3):
            cases.append(
                {
                    "name": f"Ref{i}x{count}",
                    "prompt": "One photograph of @Mira. The reference portraits show the same adult woman. "
                    + brief,
                    "seed": 46010 + i,
                    "views": count,
                }
            )
    return cases
