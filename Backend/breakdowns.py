"""Organization-scoped machine breakdown and downtime records."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, aware, db_session, now
from machines import Machine
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/breakdowns', tags=['breakdowns'])


class Breakdown(Base):
    __tablename__ = 'breakdowns'
    __table_args__ = (CheckConstraint('ended_at IS NULL OR ended_at >= started_at', name='ck_breakdown_time_order'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey('machines.id', ondelete='RESTRICT'))
    created_by_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    work_order_id: Mapped[int | None] = mapped_column(ForeignKey('work_orders.id', ondelete='RESTRICT'))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    resolution: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BreakdownInput(BaseModel):
    machine_id: int = Field(gt=0)
    work_order_id: int | None = Field(default=None, gt=0)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=5000)
    resolution: str | None = Field(default=None, max_length=5000)
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None

    @field_validator('title', 'description', mode='before')
    @classmethod
    def trim_required(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator('resolution', mode='before')
    @classmethod
    def trim_optional(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value

    @model_validator(mode='after')
    def validate_times(self):
        if self.ended_at and self.ended_at < self.started_at:
            raise ValueError('The end time cannot be before the start time.')
        if self.started_at > now() or (self.ended_at and self.ended_at > now()):
            raise ValueError('Breakdown times cannot be in the future.')
        return self


def permitted(member: Membership = Depends(context)):
    if member.role not in ('admin', 'manager', 'viewer'):
        raise HTTPException(403, 'You do not have access to breakdown records.')
    return member


def writable(member: Membership = Depends(permitted)):
    if member.role not in ('admin', 'manager'):
        raise HTTPException(403, 'Manager or admin access required.')
    return member


def find_breakdown(identifier: int, member: Membership, db: Session, lock: bool = False):
    query = select(Breakdown).where(Breakdown.id == identifier, Breakdown.organization_id == member.organization_id)
    item = db.scalar(query.with_for_update() if lock else query)
    if not item: raise HTTPException(404, 'Breakdown not found.')
    return item


def validate_links(data: BreakdownInput, member: Membership, db: Session, existing: Breakdown | None = None):
    # Lock work orders before machines, matching the fault-report workflow.
    order = None
    if data.work_order_id is not None:
        order = db.scalar(select(WorkOrder).where(WorkOrder.id == data.work_order_id,
                          WorkOrder.organization_id == member.organization_id, WorkOrder.machine_id == data.machine_id).with_for_update())
        if not order: raise HTTPException(400, 'Select a work order for this machine in your organization.')
    machine = db.scalar(select(Machine).where(Machine.id == data.machine_id, Machine.organization_id == member.organization_id).with_for_update())
    if not machine: raise HTTPException(404, 'Machine not found.')
    if machine.archived and (not existing or existing.machine_id != machine.id):
        raise HTTPException(409, 'Select an active machine.')
    return machine, order


def output(item: Breakdown, machine: Machine, order: WorkOrder | None):
    start, end = aware(item.started_at), aware(item.ended_at)
    return {'id': item.id, 'machine_id': item.machine_id, 'machine_name': machine.name,
            'asset_code': machine.asset_code, 'machine_archived': machine.archived,
            'work_order_id': item.work_order_id, 'work_order_number': order.number if order else None,
            'title': item.title, 'description': item.description, 'resolution': item.resolution,
            'started_at': start, 'ended_at': end, 'status': 'resolved' if end else 'open',
            'downtime_minutes': round((end - start).total_seconds() / 60, 2) if end else None,
            'created_at': item.created_at, 'updated_at': item.updated_at}


@router.get('')
def list_breakdowns(search: str = Query('', max_length=160), state: Literal['all', 'open', 'resolved'] = 'all',
                    page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
                    member: Membership = Depends(permitted), db: Session = Depends(db_session)):
    filters = [Breakdown.organization_id == member.organization_id, Machine.organization_id == member.organization_id]
    if state == 'open': filters.append(Breakdown.ended_at.is_(None))
    if state == 'resolved': filters.append(Breakdown.ended_at.is_not(None))
    if search.strip():
        term = search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        filters.append(or_(Breakdown.title.ilike(f'%{term}%', escape='\\'), Machine.name.ilike(f'%{term}%', escape='\\'), Machine.asset_code.ilike(f'%{term}%', escape='\\')))
    query = select(Breakdown, Machine, WorkOrder).join(Machine, Breakdown.machine_id == Machine.id).outerjoin(
        WorkOrder, (Breakdown.work_order_id == WorkOrder.id) & (WorkOrder.organization_id == member.organization_id)).where(*filters)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Breakdown.started_at.desc(), Breakdown.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [output(item, machine, order) for item, machine, order in rows], 'total': total, 'page': page, 'page_size': page_size}


@router.get('/{identifier}')
def get_breakdown(identifier: int, member: Membership = Depends(permitted), db: Session = Depends(db_session)):
    item = find_breakdown(identifier, member, db)
    return output(item, db.get(Machine, item.machine_id), db.get(WorkOrder, item.work_order_id) if item.work_order_id else None)


@router.post('', status_code=201)
def create_breakdown(data: BreakdownInput, member: Membership = Depends(writable), db: Session = Depends(db_session)):
    machine, order = validate_links(data, member, db)
    item = Breakdown(organization_id=member.organization_id, created_by_id=member.user_id, **data.model_dump())
    db.add(item); db.commit(); db.refresh(item)
    return output(item, machine, order)


@router.put('/{identifier}')
def update_breakdown(identifier: int, data: BreakdownInput, member: Membership = Depends(writable), db: Session = Depends(db_session)):
    item = find_breakdown(identifier, member, db, lock=True)
    machine, order = validate_links(data, member, db, item)
    for key, value in data.model_dump().items(): setattr(item, key, value)
    db.commit(); db.refresh(item)
    return output(item, machine, order)
