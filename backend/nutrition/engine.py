"""
Formula-based livestock diet engine — spec 6.9.

No ML model / training dataset here by design (per the scope doc, this
module is meant to use "livestock nutrition guidelines and expert
recommendations", not a learned model). This implements standard
dry-matter-intake (DMI) livestock nutrition heuristics — the same style of
rule used in NRC-derived extension guides — as a percentage of body weight,
then splits that DMI across green fodder / dry fodder / concentrate based
on species and purpose, and estimates water intake and expected weight
gain from the result.

This is a decision-support estimate, not a substitute for a qualified
livestock nutritionist or vet — every result carries that disclaimer
(see `notes` in the output and the `RECOVERING` health-status branch,
which explicitly defers to Vet-on-Demand instead of guessing at a
therapeutic diet).
"""

from decimal import Decimal, ROUND_HALF_UP

# DMI as a fraction of body weight, by animal type. Smaller ruminants eat
# more relative to their size; camels are markedly more feed-efficient.
DMI_FRACTION = {
    "COW": Decimal("0.028"),
    "BUFFALO": Decimal("0.026"),
    "GOAT": Decimal("0.035"),
    "SHEEP": Decimal("0.033"),
    "CAMEL": Decimal("0.018"),
    "OTHER": Decimal("0.028"),
}

# Purpose adjusts total DMI slightly (lactation/fattening need more intake
# than plain maintenance) and — more importantly — the fodder/concentrate
# split within that DMI.
PURPOSE_PROFILE = {
    # (dmi_multiplier, green_pct, dry_pct, concentrate_pct, daily_gain_kg_estimate_per_100kg_dmi)
    "DAIRY": (Decimal("1.15"), Decimal("0.55"), Decimal("0.20"), Decimal("0.25")),
    "MEAT": (Decimal("1.10"), Decimal("0.50"), Decimal("0.20"), Decimal("0.30")),
    "QURBANI": (Decimal("1.10"), Decimal("0.45"), Decimal("0.20"), Decimal("0.35")),
    "BREEDING": (Decimal("1.00"), Decimal("0.60"), Decimal("0.25"), Decimal("0.15")),
}

# Water intake as a multiple of DMI (liters per kg DMI). Dairy animals in
# lactation need noticeably more; camels famously need less.
WATER_MULTIPLIER = {
    "DAIRY": Decimal("4.5"),
    "MEAT": Decimal("3.5"),
    "QURBANI": Decimal("3.5"),
    "BREEDING": Decimal("3.5"),
}
WATER_MULTIPLIER_CAMEL_OVERRIDE = Decimal("2.0")

# Rough expected monthly liveweight gain (kg/month) per kg of DMI/day, used
# only for MEAT/QURBANI purposes where growth is the actual goal — for
# DAIRY/BREEDING we report a conservative maintenance-level estimate
# instead, since the point of that feed isn't weight gain.
GAIN_FACTOR_PER_KG_DMI = {
    "MEAT": Decimal("0.55"),
    "QURBANI": Decimal("0.65"),
    "DAIRY": Decimal("0.15"),
    "BREEDING": Decimal("0.15"),
}


def _round2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_diet_plan(animal_type: str, weight_kg, purpose: str, health_status: str = "HEALTHY", age_months: int = 12):
    """
    Returns a dict of plan outputs. `weight_kg` may be int/float/Decimal/str
    — always coerced to Decimal so results are exact, not float-rounded.
    """
    weight = Decimal(str(weight_kg))
    dmi_fraction = DMI_FRACTION.get(animal_type, DMI_FRACTION["OTHER"])
    dmi_multiplier, green_pct, dry_pct, conc_pct = PURPOSE_PROFILE.get(purpose, PURPOSE_PROFILE["BREEDING"])

    # Young animals (under ~6 months) are typically still nursing/starter-fed
    # rather than on a full adult ration — flag it instead of producing a
    # misleading adult-scale plan.
    young_animal = age_months < 6

    base_dmi = weight * dmi_fraction
    dmi = base_dmi * dmi_multiplier

    # A recovering/sick animal should not be pushed onto a full-intake
    # fattening ration — reduce total DMI target and concentrate share,
    # and strongly recommend a vet consult rather than home-adjusting a
    # therapeutic diet.
    if health_status == "RECOVERING":
        dmi = dmi * Decimal("0.75")
        conc_pct = conc_pct * Decimal("0.6")
        green_pct = Decimal("1") - conc_pct - dry_pct
    elif health_status == "UNDERWEIGHT":
        dmi = dmi * Decimal("1.10")

    green_kg = dmi * green_pct
    dry_kg = dmi * dry_pct
    concentrate_kg = dmi * conc_pct

    water_multiplier = WATER_MULTIPLIER_CAMEL_OVERRIDE if animal_type == "CAMEL" else WATER_MULTIPLIER.get(purpose, Decimal("3.5"))
    water_liters = dmi * water_multiplier

    gain_factor = GAIN_FACTOR_PER_KG_DMI.get(purpose, Decimal("0.15"))
    daily_gain = dmi * gain_factor * Decimal("0.1")  # scaled so results land in a realistic 0.1-1.0 kg/day band
    monthly_gain = daily_gain * Decimal("30")
    if health_status == "RECOVERING":
        monthly_gain = monthly_gain * Decimal("0.5")

    notes_parts = []
    if young_animal:
        notes_parts.append(
            "This animal is under 6 months old — young animals typically need a starter/nursing-appropriate "
            "diet rather than a full adult ration. Treat these figures as directional only."
        )
    if health_status == "RECOVERING":
        notes_parts.append(
            "Intake has been reduced for a recovering animal. This is a general guideline only — book a "
            "Vet-on-Demand consultation for a proper recovery diet plan."
        )
    elif health_status == "UNDERWEIGHT":
        notes_parts.append("Intake has been increased slightly to support catch-up weight gain.")
    notes_parts.append(
        "This is an automated estimate based on general livestock nutrition guidelines, not a substitute "
        "for a qualified nutritionist or veterinarian."
    )

    return {
        "dry_matter_intake_kg": _round2(dmi),
        "green_fodder_kg": _round2(green_kg),
        "dry_fodder_kg": _round2(dry_kg),
        "concentrate_kg": _round2(concentrate_kg),
        "water_liters": _round2(water_liters),
        "expected_weight_gain_kg_per_month": _round2(monthly_gain),
        "notes": " ".join(notes_parts),
    }
