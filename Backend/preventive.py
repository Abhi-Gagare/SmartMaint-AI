"""Organization-scoped preventive schedules and explicit work-order generation."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, db_session, now
from machines import Machine
from organizations import Membership, manager
from work_orders import WorkOrder

router = APIRouter(prefix='/api/preventive', tags=['preventive maintenance'])
Priority = Literal['low', 'medium', 'high', 'critical']


class PreventiveSchedule(Base):
    __tablename__ = 'preventive_schedules'
    __table_args__ = (CheckConstraint('interval_days BETWEEN 1 AND 3650', name='ck_preventive_interval'),
                      CheckConstraint("priority IN ('low','medium','high','critical')", name='ck_preventive_priority'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey('machines.id', ondelete='RESTRICT'))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20))
    interval_days: Mapped[int] = mapped_column(Integer)
    next_due: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PreventiveOccurrence(Base):
    __tablename__ = 'preventive_occurrences'
    __table_args__ = (UniqueConstraint('schedule_id', 'due_date', name='uq_preventive_schedule_due'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey('preventive_schedules.id', ondelete='RESTRICT'), index=True)
    due_date: Mapped[date] = mapped_column(Date)
    work_order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id', ondelete='RESTRICT'), unique=True)


class ScheduleInput(BaseModel):
    machine_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    priority: Priority = 'medium'
    interval_days: int = Field(ge=1, le=3650)
    next_due: date
    active: bool = True

    @field_validator('title', mode='before')
    @classmethod
    def trim_title(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator('description', mode='before')
    @classmethod
    def trim_description(cls, value):
        return value.strip() or None if isinstance(value, str) else value


def schedule_out(item: PreventiveSchedule, machine: Machine, today: date):
    return {'id': item.id, 'machine_id': item.machine_id, 'machine_name': machine.name,
            'asset_code': machine.asset_code, 'machine_archived': machine.archived,
            'title': item.title, 'description': item.description, 'priority': item.priority,
            'interval_days': item.interval_days, 'next_due': item.next_due, 'active': item.active,
            'due': item.active and item.next_due <= today,
            'created_at': item.created_at, 'updated_at': item.updated_at}


def find_schedule(identifier: int, member: Membership, db: Session, lock: bool = False):
    query = select(PreventiveSchedule).where(PreventiveSchedule.id == identifier,
                                             PreventiveSchedule.organization_id == member.organization_id)
    item = db.scalar(query.with_for_update() if lock else query)
    if not item:
        raise HTTPException(404, 'Schedule not found.')
    return item


def find_machine(identifier: int, member: Membership, db: Session, allow_archived: bool = False, lock: bool = False):
    query = select(Machine).where(Machine.id == identifier, Machine.organization_id == member.organization_id)
    machine = db.scalar(query.with_for_update() if lock else query)
    if not machine:
        raise HTTPException(404, 'Machine not found.')
    if machine.archived and not allow_archived:
        raise HTTPException(409, 'Select an active machine.')
    return machine


@router.get('')
def list_schedules(search: str = Query('', max_length=160), state: Literal['all', 'due', 'upcoming', 'paused'] = 'all',
                   page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
                   member: Membership = Depends(manager), db: Session = Depends(db_session)):
    today = now().date()
    filters = [PreventiveSchedule.organization_id == member.organization_id]
    if state == 'due': filters += [PreventiveSchedule.active.is_(True), PreventiveSchedule.next_due <= today]
    if state == 'upcoming': filters += [PreventiveSchedule.active.is_(True), PreventiveSchedule.next_due > today]
    if state == 'paused': filters += [PreventiveSchedule.active.is_(False)]
    if search.strip():
        term = search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        filters.append(or_(PreventiveSchedule.title.ilike(f'%{term}%', escape='\\'), Machine.name.ilike(f'%{term}%', escape='\\'), Machine.asset_code.ilike(f'%{term}%', escape='\\')))
    query = select(PreventiveSchedule, Machine).join(Machine, PreventiveSchedule.machine_id == Machine.id).where(*filters)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(PreventiveSchedule.next_due, PreventiveSchedule.id).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [schedule_out(s, m, today) for s, m in rows], 'total': total, 'page': page, 'page_size': page_size, 'as_of': today}


@router.post('', status_code=201)
def create_schedule(data: ScheduleInput, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    machine = find_machine(data.machine_id, member, db)
    item = PreventiveSchedule(organization_id=member.organization_id, **data.model_dump())
    db.add(item); db.commit(); db.refresh(item)
    return schedule_out(item, machine, now().date())


@router.put('/{identifier}')
def update_schedule(identifier: int, data: ScheduleInput, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    item = find_schedule(identifier, member, db, lock=True)
    machine = find_machine(data.machine_id, member, db, allow_archived=(data.machine_id == item.machine_id and not data.active))
    for field, value in data.model_dump().items(): setattr(item, field, value)
    db.commit(); db.refresh(item)
    return schedule_out(item, machine, now().date())


@router.post('/{identifier}/generate', status_code=201)
def generate_order(identifier: int, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    item = find_schedule(identifier, member, db, lock=True)
    if not item.active: raise HTTPException(409, 'Resume this schedule before creating a work order.')
    find_machine(item.machine_id, member, db, lock=True)
    if item.next_due > now().date(): raise HTTPException(409, 'This schedule is not due yet.')
    if db.scalar(select(PreventiveOccurrence.id).where(PreventiveOccurrence.schedule_id == item.id, PreventiveOccurrence.due_date == item.next_due)):
        raise HTTPException(409, 'A work order already exists for this scheduled date. Update the next due date.')
    try: following_due = item.next_due + timedelta(days=item.interval_days)
    except OverflowError: raise HTTPException(422, 'The next scheduled date is outside the supported range.')
    order = WorkOrder(number='WO-'+uuid4().hex.upper(), owner_id=member.user_id,
                      organization_id=member.organization_id, machine_id=item.machine_id,
                      title=item.title, description=item.description, priority=item.priority,
                      order_type='preventive', status='open', due_date=item.next_due,
                      checklist=[], labor_hours=Decimal('0'), repair_cost=Decimal('0'))
    db.add(order); db.flush()
    db.add(PreventiveOccurrence(schedule_id=item.id, due_date=item.next_due, work_order_id=order.id))
    item.next_due = following_due
    db.commit()
    return {'work_order_id': order.id, 'work_order_number': order.number, 'next_due': item.next_due}
