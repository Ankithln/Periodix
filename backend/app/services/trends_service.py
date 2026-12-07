"""Periodic Trends Laboratory analytics and element comparison service (Phase 6)."""

from app.data.elements_data import VALIDATED_ELEMENTS

TREND_EXPLANATIONS = {
    "atomic_radius_pm": {
        "key": "atomic_radius_pm",
        "label": "Atomic Radius",
        "unit": "pm",
        "across_period": "Decreases left to right as effective nuclear charge (Z_eff) increases within the same principal shell.",
        "down_group": "Increases top to bottom as electrons occupy higher principal energy levels (n = 1 -> 7) with greater inner-shell shielding.",
        "notable_exception": "Lanthanide contraction (poor 4f shielding) keeps Period 6 d-block metals like Hf (208 pm) nearly equal in size to Period 5 Zr (206 pm).",
    },
    "electronegativity": {
        "key": "electronegativity",
        "label": "Electronegativity (Pauling)",
        "unit": "Pauling units",
        "across_period": "Increases left to right toward Group 17 Halogens as smaller atomic radii and higher Z_eff attract bonding electrons more strongly.",
        "down_group": "Decreases down a group because valence orbitals sit farther from the nucleus and experience stronger shielding.",
        "notable_exception": "Noble gases like He, Ne, and Ar have null Pauling values because they do not readily form stable covalent bonds.",
    },
    "ionization_energy_ev": {
        "key": "ionization_energy_ev",
        "label": "First Ionization Energy",
        "unit": "eV",
        "across_period": "Generally increases left to right, peaking at Group 18 Noble Gases whose closed shells strongly resist electron removal.",
        "down_group": "Decreases down a group as outer valence electrons reside farther from nuclear attraction.",
        "notable_exception": "Subshell dips occur from Group 2 -> 13 (Be 9.32 eV -> B 8.30 eV, removing a higher-energy 2p electron) and Group 15 -> 16 (N 14.53 eV -> O 13.62 eV, spin-pairing repulsion).",
    },
    "atomic_mass": {
        "key": "atomic_mass",
        "label": "Atomic Mass",
        "unit": "u",
        "across_period": "Increases steadily with atomic number Z as both protons and stabilizing neutrons accumulate in the nucleus.",
        "down_group": "Increases rapidly down each group across successive periods.",
        "notable_exception": "Mass inversions occur where neutron-rich isotopes raise average mass—for example Tellurium (Z=52, 127.60 u) vs Iodine (Z=53, 126.90 u).",
    },
}


def get_periodic_trends(
    metric: str = "ionization_energy_ev",
    period: int | None = None,
    group: str | None = None,
) -> dict:
    """Return validated elemental series for the requested periodic trend metric."""
    valid_metric = metric if metric in TREND_EXPLANATIONS else "ionization_energy_ev"
    elements = list(VALIDATED_ELEMENTS)

    if period is not None:
        elements = [el for el in elements if el.period == period]
    if group and group != "all":
        if group == "f-block":
            elements = [el for el in elements if el.group is None]
        else:
            try:
                g_num = int(group)
                elements = [el for el in elements if el.group == g_num]
            except ValueError:
                elements = []

    series = []
    for el in elements:
        val = getattr(el, valid_metric)
        series.append(
            {
                "atomic_number": el.atomic_number,
                "symbol": el.symbol,
                "name": el.name,
                "category": el.category,
                "period": el.period,
                "group": el.group,
                "value": val,
                "atomic_radius_pm": el.atomic_radius_pm,
                "electronegativity": el.electronegativity,
                "ionization_energy_ev": el.ionization_energy_ev,
                "atomic_mass": el.atomic_mass,
            }
        )

    return {
        "metric": valid_metric,
        "meta": TREND_EXPLANATIONS[valid_metric],
        "available_metrics": list(TREND_EXPLANATIONS.values()),
        "count": len(series),
        "series": series,
    }


def compare_elements(atomic_numbers: list[int]) -> dict:
    """Compare up to 6 selected elements across all four periodic trend dimensions."""
    by_z = {el.atomic_number: el for el in VALIDATED_ELEMENTS}
    selected = []
    seen = set()
    for z in atomic_numbers[:6]:
        if z in by_z and z not in seen:
            seen.add(z)
            el = by_z[z]
            selected.append(el.model_dump())

    return {
        "count": len(selected),
        "elements": selected,
    }
