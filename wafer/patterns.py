"""Plain texts about the 9 classes. The sources are in docs/research.md. A link to a cause is a starting point, not proof."""

PATTERNS = {
    "none": ("The failed dies are spread without a clear shape. Mostly few, sometimes many.",
             "Normal background.", "Nothing special. Watch the yield."),
    "Center": ("A group of failed dies in the middle of the wafer.",
               "Often linked to spin or dispense problems, uneven polishing (CMP), or the middle of a process chamber.",
               "Coating and polishing steps"),
    "Donut": ("A ring of failed dies between the middle and the edge.",
              "Often linked to the photoresist layer (the light-sensitive layer), spin problems, or a tool problem.",
              "Coating step, batch of the resist"),
    "Edge-Loc": ("A group of failed dies at one part of the edge.",
                 "Often linked to contact during handling, a local fault at the edge, or uneven polishing.",
                 "Handling robots and grippers"),
    "Edge-Ring": ("A band of failed dies around the whole edge.",
                  "Often linked to edge effects when a layer is added (deposition) or removed (etching).",
                  "Edge parts of the process chamber"),
    "Loc": ("A group of failed dies that is not in the middle and not at the edge.",
            "No clear cause was found in the sources. A local fault is only a guess.",
            "Compare with other wafers of the same lot"),
    "Near-full": ("Almost every die failed.",
                  "Often linked to a gross fault, for example a wrong recipe or a skipped step.",
                  "Process history of the lot"),
    "Random": ("Very many failed dies everywhere, about half on average, without a clear shape.",
               "Often linked to particles or general contamination.",
               "Particle counts"),
    "Scratch": ("A thin line or arc of failed dies.",
                "Often linked to handling, or to the polishing tool (CMP) when it is an arc.",
                "Handling path, polishing tool"),
}

# Clear test wafers where the model was right, chosen by eye. The Overview page shows one of each pattern.
EXAMPLES = {"none": 686093, "Center": 764531, "Donut": 279055, "Edge-Loc": 756465, "Edge-Ring": 385202, "Loc": 767434,
            "Near-full": 728673, "Random": 124697, "Scratch": 685612}
