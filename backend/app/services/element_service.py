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

_CATEGORY_COUNTS = Counter(el.category for el in VALIDATED_ELEMENTS)
_CATEGORIES_META = [
    {
        "key": key,
        "label": label,
        "count": _CATEGORY_COUNTS.get(key, 0),
    }
    for key, label in CATEGORY_LABELS.items()
]
_ELEMENT_DICTS = [el.model_dump() for el in VALIDATED_ELEMENTS]
_SYMBOL_INDEX = {el.symbol.lower(): idx for idx, el in enumerate(VALIDATED_ELEMENTS)}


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

    return {
        "total": len(VALIDATED_ELEMENTS),
        "filtered_count": len(results),
        "categories": _CATEGORIES_META,
        "elements": [_ELEMENT_DICTS[el.atomic_number - 1] for el in results],
    }


def get_element_by_number(atomic_number: int) -> dict | None:
    """Return a single validated element record by atomic number (1..118)."""
    if not (1 <= atomic_number <= 118):
        return None
    return _ELEMENT_DICTS[atomic_number - 1]


def get_element_by_symbol(symbol: str) -> dict | None:
    """Return a single validated element record by case-insensitive IUPAC symbol."""
    idx = _SYMBOL_INDEX.get(symbol.strip().lower())
    return _ELEMENT_DICTS[idx] if idx is not None else None
