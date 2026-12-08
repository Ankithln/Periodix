"""FastAPI endpoints for the 118-element Periodic Table."""

from fastapi import APIRouter, HTTPException, Query, Response

from app.services.element_service import (
    get_element_by_number,
    get_element_by_symbol,
    list_elements,
)

router = APIRouter(prefix="/api/elements", tags=["elements"])


@router.get("")
def read_elements(
    response: Response,
    search: str | None = Query(default=None, description="Filter by name, symbol, or atomic number"),
    category: str | None = Query(default=None, description="Filter by element family key"),
    group: str | None = Query(default=None, description="Filter by IUPAC group (1-18 or f-block)"),
    period: int | None = Query(default=None, ge=1, le=7, description="Filter by period (1-7)"),
    state: str | None = Query(default=None, description="Filter by STP physical state"),
) -> dict:
    """Return validated chemical elements matching optional filters."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return list_elements(
        search=search,
        category=category,
        group=group,
        period=period,
        state=state,
    )


@router.get("/symbol/{symbol}")
def read_element_by_symbol(symbol: str) -> dict:
    """Fetch an element by its IUPAC chemical symbol."""
    element = get_element_by_symbol(symbol)
    if element is None:
        raise HTTPException(status_code=404, detail=f"Element with symbol '{symbol}' not found.")
    return element


@router.get("/{atomic_number}")
def read_element_by_number(atomic_number: int) -> dict:
    """Fetch an element by its atomic number (1..118)."""
    element = get_element_by_number(atomic_number)
    if element is None:
        raise HTTPException(
            status_code=404,
            detail=f"Element with atomic number {atomic_number} not found (valid range: 1-118).",
        )
    return element
