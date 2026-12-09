"""Topology library (A-H plus hybrids), component data and the mitigation library.

A topology is a bitmask of modules. Every topology is scored by the same model,
so the machine is free to conclude that a different architecture beats the seed
concept. That is a required outcome, not a failure.

Modules
    0 SKIN      dissipative outer layer + conductive bus (the seed idea)
    1 CARTRIDGE swap cartridge: series resistor, tip plate, sensor
    2 CLAMP     active field-emission / pre-bleed clamp to a few kV
    3 UV        UV photoemission bleed lamp at the lander
    4 TETHER    wand / tether that bonds the suit to the lander ground point
    5 HANDRAIL  lander-side dissipative contact points (needs NASA confirmation)
    6 CONTACTOR plasma contactor (gas consumable, heavy)
    7 REUSE     reusable cartridge/contacts instead of four single-use ones
"""

from __future__ import annotations

SKIN = 1 << 0
CARTRIDGE = 1 << 1
CLAMP = 1 << 2
UV = 1 << 3
TETHER = 1 << 4
HANDRAIL = 1 << 5
CONTACTOR = 1 << 6
REUSE = 1 << 7

MODULE_NAMES = {
    SKIN: "dissipative skin",
    CARTRIDGE: "swap cartridge",
    CLAMP: "field-emission clamp",
    UV: "UV photoemission bleed",
    TETHER: "wand/tether bond",
    HANDRAIL: "lander-side contacts",
    CONTACTOR: "plasma contactor",
    REUSE: "reusable interface",
}

# Named topologies from the brief. The seed concept is A.
NAMED = {
    "A": SKIN | CARTRIDGE,
    "B": SKIN,
    "C": CLAMP | CARTRIDGE,
    "D": UV,
    "E": TETHER,
    "F": HANDRAIL,
    "G": CONTACTOR,
}

# Component properties. Masses come from the registry; these are the non-mass
# properties that no open source pins down, so each is marked A (assumption) and
# is carried in the reliability model rather than asserted.
COMPONENT_TRL = {
    SKIN: 3,         # A: no space-rated dissipative MXene composite exists
    CARTRIDGE: 5,    # A: high-voltage resistor cartridges are standard practice
    CLAMP: 4,        # A: field-emitter clamps exist; no space qualification
    UV: 3,           # A: UV lamps fly; photoemission bleeding at this scale does not
    TETHER: 7,       # A: bonding straps are routine
    HANDRAIL: 6,     # A: dissipative coatings on structures are routine
    CONTACTOR: 8,    # A: ISS plasma contactor heritage
    REUSE: 4,        # A: connector cycling in dust is unproven
}

COMPLEXITY_POINTS = {
    SKIN: 3, CARTRIDGE: 2, CLAMP: 2, UV: 2, TETHER: 1, HANDRAIL: 2,
    CONTACTOR: 4, REUSE: 2,
}

# Series reliability per EVA (failure probability). ASSUMPTION, wide. These
# values do NOT enter R: they only order the Pareto search (objective f4).
COMPONENT_FAILURE = {
    SKIN: 0.02, CARTRIDGE: 0.03, CLAMP: 0.05, UV: 0.08, TETHER: 0.02,
    HANDRAIL: 0.03, CONTACTOR: 0.10, REUSE: 0.05,
}

# Power draw is in the registry (P_contactor_w, P_sensor_w).


def modules(mask: int) -> list[str]:
    return [MODULE_NAMES[bit] for bit in sorted(MODULE_NAMES) if mask & bit]


def name(mask: int) -> str:
    for label, m in NAMED.items():
        if mask == m:
            return label
    return "+".join(_short(bit) for bit in sorted(MODULE_NAMES) if mask & bit) or "none"


def _short(bit: int) -> str:
    return {
        SKIN: "skin", CARTRIDGE: "cart", CLAMP: "clamp", UV: "uv",
        TETHER: "tether", HANDRAIL: "rail", CONTACTOR: "contactor",
        REUSE: "reuse",
    }[bit]


def trl(mask: int) -> int:
    bits = [b for b in MODULE_NAMES if mask & b]
    return min(COMPONENT_TRL[b] for b in bits) if bits else 0


def complexity(mask: int) -> int:
    return sum(COMPLEXITY_POINTS[b] for b in MODULE_NAMES if mask & b)


def has(mask: int, bit: int) -> bool:
    return bool(mask & bit)


def needs_nasa_confirmation(mask: int) -> bool:
    return has(mask, HANDRAIL)


def repair(mask: int) -> int:
    """A topology must do something: at least one charge path or preconditioning."""
    if mask == 0:
        return SKIN | CARTRIDGE
    return mask


# --------------------------------------------------------------------------- #
# The mitigation library (research phase adds to this only with a source)
# --------------------------------------------------------------------------- #

LIBRARY = [
    {
        "id": "M-SKIN",
        "name": "Dissipative outer layer with conductive bus",
        "module": SKIN,
        "source": "Shankar et al. 2023, 2D Mater. 10 044001 (MXene film sheet resistance and aging); Campbell et al. 2024, ICES-2024-475 (dissipative suit materials)",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10373437/",
        "tier": "T1",
        "evidence": "Film sheet resistance 0.37-58 ohm/sq measured; aging 5-32x in 30 days. No dissipative 1e6-1e12 ohm/sq composite exists in the literature read.",
        "weakness": "The resistances that matter (1e4-1e12 ohm/sq) are unmeasured.",
    },
    {
        "id": "M-CART",
        "name": "Series resistor in a swap cartridge",
        "module": CARTRIDGE,
        "source": "NASA-HDBK-4002B (2022), charging mitigation; ICES-2024-475 conclusion on grounding/bonding",
        "url": "https://standards.nasa.gov/sites/default/files/standards/NASA/B/0/2022-06-07-NASA-HDBK-4002B-Approved.pdf",
        "tier": "T1",
        "evidence": "Resistors are the standard way to limit discharge current; 100 MOhm gives 1 mA at 100 kV.",
        "weakness": "The resistor limits current, not the tip capacitance. A 1 pF tip still releases 5 mJ.",
    },
    {
        "id": "M-CLAMP",
        "name": "Field-emission pre-bleed clamp",
        "module": CLAMP,
        "source": "Fowler & Nordheim 1928, Proc. R. Soc. A 119 173 (field emission); NASA-HDBK-4002B",
        "url": "https://royalsocietypublishing.org/doi/10.1098/rspa.1928.0091",
        "tier": "T1",
        "evidence": "Field emission starts near 1e9 V/m; a 200x enhanced emitter reaches it at 5e6 V/m.",
        "weakness": "Emitter geometry and erosion are unmeasured; clamp current must exceed the charging current.",
    },
    {
        "id": "M-UV",
        "name": "UV photoemission bleed at the lander",
        "module": UV,
        "source": "Poppe, Halekas & Horanyi 2011, GRL 38 L15103 (photoelectron current 4.5e-6 A/m^2, T_ph 2.2 eV)",
        "url": "https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2010GL046119",
        "tier": "T1",
        "evidence": "Sunlight already bleeds a sunlit surface; a lamp can do the same in shadow.",
        "weakness": "Lamp power, UV hazard to the crew and to the film, and yield on a dusty surface are all unquantified.",
    },
    {
        "id": "M-TETHER",
        "name": "Wand or tether to a lander grounding point",
        "module": TETHER,
        "source": "Campbell et al. 2024, ICES-2024-475 (Apollo and ISS EMU grounded the crew through the biomedical harness); Jackson et al. 2012, NTRS 20120012578",
        "url": "https://ntrs.nasa.gov/api/citations/20240006152/downloads/ICES-2024-475%20-%20ESD%20in%20Spacesuits%20-%20Final.pdf",
        "tier": "T1",
        "evidence": "Grounding is the historical, verifiable control. A wand makes the first contact deliberate and shortens the approach gap.",
        "weakness": "The first touch still releases the tip capacitance unless the wand itself is dissipative.",
    },
    {
        "id": "M-RAIL",
        "name": "Lander-side dissipative handrails and ladder",
        "module": HANDRAIL,
        "source": "NASA tournament page (attachment points on the lander are a stated design assumption)",
        "url": "https://work.crowdplat.com/challenge/lunar-grounding-challenge",
        "tier": "T1",
        "evidence": "The challenge states the lander will have attachment points.",
        "weakness": "Whether lander-side hardware counts against the 20 kg and is allowed at all needs NASA confirmation.",
    },
    {
        "id": "M-CONT",
        "name": "Plasma contactor",
        "module": CONTACTOR,
        "source": "ISS plasma contactor heritage (qualitative only; no mass or power source read)",
        "url": "",
        "tier": "A",
        "evidence": "A contactor can hold a structure near plasma potential.",
        "weakness": "It needs expellant gas, which is a consumable on the Moon: 4 EVAs x 10 days of gas is a new tank, not a coating.",
    },
    {
        "id": "M-CARBON",
        "name": "Wool with carbon yarn as the dissipative layer",
        "module": SKIN,
        "source": "Campbell et al. 2024, ICES-2024-475, Table 5 (ESD_16: dissipative at 0 % and 40 % RH, 0.30 uJ extracted energy)",
        "url": "https://ntrs.nasa.gov/api/citations/20240006152/downloads/ICES-2024-475%20-%20ESD%20in%20Spacesuits%20-%20Final.pdf",
        "tier": "T1",
        "evidence": "Measured dissipative behaviour independent of humidity, with the lowest discharge energy of the 16 samples tested.",
        "weakness": "0.30 uJ was measured at -507 V, not at 100 kV. Extrapolation is the open question.",
    },
    {
        "id": "M-BOND",
        "name": "Bond the crew to the PLSS (biomedical harness)",
        "module": TETHER,
        "source": "Campbell et al. 2024, ICES-2024-475, Conclusion (Apollo and Shuttle/ISS EMU grounded the crew to the PLSS)",
        "url": "https://ntrs.nasa.gov/api/citations/20240006152/downloads/ICES-2024-475%20-%20ESD%20in%20Spacesuits%20-%20Final.pdf",
        "tier": "T1",
        "evidence": "Flown and verified on every US suit. It bleeds in-suit charge continuously.",
        "weakness": "It grounds the crew to the suit, not the suit to the lander: the outer layer can still float.",
    },
    {
        "id": "M-EDS",
        "name": "Electrodynamic dust shield on the contact surfaces",
        "module": SKIN,
        "source": "NASA KSC Electrostatics and Surface Physics Lab EDS work (qualitative; no number read by this build)",
        "url": "",
        "tier": "A",
        "evidence": "Dust removal would keep the contact surfaces clean.",
        "weakness": "Power, mass and the effect on contact resistance are unquantified.",
    },
]


def library_for_weakness(weak: str) -> list[dict]:
    """Research phase: pick library entries that target the named weak point."""
    out = []
    for item in LIBRARY:
        text = (item["weakness"] + " " + item["evidence"]).lower()
        if any(tok and tok in text for tok in weak.lower().split()):
            out.append(item)
    return out
