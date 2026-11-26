"""Countries. Numbers themselves are sold by service (routes/number_services.py); individual lines are
not listed publicly any more — a free line is assigned when an order is placed."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from schemas.numbers import CountryOut
from services.numbers import inventory as inventory_service

router = APIRouter(prefix="/api", tags=["Numbers"])


@router.get("/countries", response_model=list[CountryOut])
def list_countries(with_stock: bool = Query(False, description="Only countries with available numbers"), db: Session = Depends(get_db)):
    rows = inventory_service.countries_with_counts(db, only_active=True, only_with_stock=with_stock)
    return [CountryOut(id=c.id, name=c.name, iso_code=c.iso_code, dial_code=c.dial_code, is_active=c.is_active, available_count=n)
            for c, n in rows]
