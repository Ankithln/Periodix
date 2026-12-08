"""FastAPI endpoints for the Periodic Trends Laboratory."""

from fastapi import APIRouter, HTTPException, Query, Response

from app.services.trends_service import compare_elements, get_periodic_trends

router = APIRouter(prefix="/api/trends", tags=["trends"])


@router.get("")
def read_trends(
    response: Response,
    metric: str = Query(
        default="ionization_energy_ev",
        description="Metric key: atomic_radius_pm, electronegativity, ionization_energy_ev, atomic_mass",
    ),
    period: int | None = Query(default=None, ge=1, le=7),
    group: str | None = Query(default=None),
) -> dict:
    """Return periodic trend series and scientific explanations."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return get_periodic_trends(metric=metric, period=period, group=group)


@router.get("/compare")
def read_element_comparison(
    ids: str = Query(..., description="Comma-separated atomic numbers, e.g. 3,11,19,37"),
) -> dict:
    """Compare up to 6 selected elements across periodic properties."""
    parsed: list[int] = []
    for chunk in ids.split(","):
        cleaned = chunk.strip()
        if not cleaned:
            continue
        if not cleaned.isdigit():
            raise HTTPException(status_code=400, detail=f"Invalid atomic number '{cleaned}'.")
        num = int(cleaned)
        if not (1 <= num <= 118):
            raise HTTPException(status_code=400, detail=f"Atomic number {num} out of range 1..118.")
        parsed.append(num)

    if not parsed:
        raise HTTPException(status_code=400, detail="Provide at least one atomic number to compare.")

    return compare_elements(parsed)
