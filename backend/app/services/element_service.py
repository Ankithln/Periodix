"""Service layer for querying and filtering the validated 118-element periodic dataset."""

from collections import Counter

from app.data.elements_data import VALIDATED_ELEMENTS, ElementRecord

CATEGORY_LABELS = {
    "alkali-metal": "Alkali Metals",
    "alkaline-earth-metal": "Alkaline Earth Metals",
    "transition-metal": "Transition Metals",
    "post-transition-metal": "Post-Transition Metals",
    "metalloid": "Metalloids",
    "reactive-nonmetal": "Reactive Nonmetals",
    "noble-gas": "Noble Gases",
    "lanthanide": "Lanthanides",
    "actinide": "Actinides",
    "unknown": "Unknown Properties",
}


def list_elements(
    search: str | None = None,
    category: str | None = None,
    group: str | None = None,
    period: int | None = None,
    state: str | None = None,
) -> dict:
    """Filter the validated 118 chemical elements by search query, category, group, period, and state."""
    results: list[ElementRecord] = list(VALIDATED_ELEMENTS)

    if search and search.strip():
        query = search.strip().lower()
        if query.isdigit():
            target_z = int(query)
            results = [
                el
                for el in results
                if el.atomic_number == target_z or str(el.atomic_number).startswith(query)
            ]
        else:
            results = [
                el
                for el in results
                if query in el.name.lower() or query in el.symbol.lower()
            ]

    if category and category != "all":
        results = [el for el in results if el.category == category]

    if group and group != "all":
        if group == "f-block":
            results = [el for el in results if el.group is None]
        else:
            try:
                group_num = int(group)
                results = [el for el in results if el.group == group_num]
            except ValueError:
                results = []

    if period is not None:
        results = [el for el in results if el.period == period]

    if state and state != "all":
        results = [el for el in results if el.physical_state.lower() == state.lower()]

    category_counts = Counter(el.category for el in VALIDATED_ELEMENTS)

    return {
        "total": len(VALIDATED_ELEMENTS),
        "filtered_count": len(results),
        "categories": [
            {
                "key": key,
                "label": label,
                "count": category_counts.get(key, 0),
            }
            for key, label in CATEGORY_LABELS.items()
        ],
        "elements": [el.model_dump() for el in results],
    }


def get_element_by_number(atomic_number: int) -> dict | None:
    """Return a single validated element record by atomic number (1..118)."""
    if not (1 <= atomic_number <= 118):
        return None
    return VALIDATED_ELEMENTS[atomic_number - 1].model_dump()


def get_element_by_symbol(symbol: str) -> dict | None:
    """Return a single validated element record by case-insensitive IUPAC symbol."""
    normalized = symbol.strip().lower()
    for el in VALIDATED_ELEMENTS:
        if el.symbol.lower() == normalized:
            return el.model_dump()
    return None
