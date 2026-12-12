from datetime import date, datetime, time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import Uuid, literal_column, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Service, Specialist, Slot, User
from app.schemas import ServiceOut, SlotOut, SpecialistOut
from app.auth import get_current_user, require_active_user, session_user_id
from app.schedule_cache import load_cached_slots, schedule_cache, schedule_cache_key, store_cached_slots

router=APIRouter()


def authorize_schedule(request: Request, db: Session = Depends(get_db)) -> UUID | None:
    if schedule_cache is None:
        get_current_user(request, db)
        return None

    # Read the revision in the same SQL statement that checks the user.
    revision = literal_column("(SELECT version FROM schedule_cache_revision WHERE id = 1)", type_=Uuid)
    row = db.execute(select(User, revision).where(User.id == session_user_id(request))).first()
    user, version = (None, None) if row is None else row
    require_active_user(user)
    return version


@router.get("/specialists",response_model=list[SpecialistOut])
def specialists(db: Session=Depends(get_db),user=Depends(get_current_user)):
    return db.query(Specialist).order_by(Specialist.id).all()

@router.get("/services",response_model=list[ServiceOut])
def services(db: Session=Depends(get_db),user=Depends(get_current_user)):
    return db.query(Service).order_by(Service.id).all()

@router.get("/slots",response_model=list[SlotOut])
def slots(
    specialist_id: int|None=Query(default=None),
    service_id: int|None=Query(default=None),
    available: bool=True,
    limit: int=50,
    from_date: date | None = None,
    to_date: date | None = None,
    db: Session=Depends(get_db),
    revision: UUID | None = Depends(authorize_schedule),
):
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(status_code=422, detail="Начало периода позже его окончания")

    key = None
    if revision is not None:
        key = schedule_cache_key(specialist_id, service_id, from_date, to_date, available, limit, revision)
        cached = load_cached_slots(key)
        if cached is not None:
            return cached

    query=db.query(Slot).filter(Slot.is_available==available)
    if specialist_id is not None:
        query=query.filter(Slot.specialist_id==specialist_id)
    if service_id is not None:
        query=query.filter(Slot.service_id==service_id)
    if from_date is not None:
        query = query.filter(Slot.start_at >= datetime.combine(from_date, time.min))
    if to_date is not None:
        query = query.filter(Slot.start_at <= datetime.combine(to_date, time.max))
    rows = query.order_by(Slot.start_at).limit(limit).all()
    if key is None:
        return rows
    result = [SlotOut.model_validate(row) for row in rows]
    store_cached_slots(key, result)
    return result
