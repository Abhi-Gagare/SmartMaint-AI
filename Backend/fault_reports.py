"""Technician fault reports with explicit manager review and breakdown conversion."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from breakdowns import Breakdown
from machines import Machine
from main import Base, User, db_session, now
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/fault-reports', tags=['fault reports'])


class FaultReport(Base):
    __tablename__ = 'fault_reports'
    __table_args__ = (CheckConstraint("status IN ('submitted','reviewed','converted','cancelled')", name='ck_fault_report_status'),
                      CheckConstraint("(status = 'converted') = (breakdown_id IS NOT NULL)", name='ck_fault_report_breakdown'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    work_order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id', ondelete='RESTRICT'))
    machine_id: Mapped[int] = mapped_column(ForeignKey('machines.id', ondelete='RESTRICT'))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default='submitted')
    breakdown_id: Mapped[int | None] = mapped_column(ForeignKey('breakdowns.id', ondelete='RESTRICT'), unique=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FaultInput(BaseModel):
    model_config = {'extra': 'forbid'}
    work_order_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=5000)
    occurred_at: AwareDatetime

    @field_validator('title', 'description', mode='before')
    @classmethod
    def trim(cls, value): return value.strip() if isinstance(value, str) else value

    @field_validator('occurred_at')
    @classmethod
    def not_future(cls, value):
        if value > now(): raise ValueError('The occurrence time cannot be in the future.')
        return value


def allowed(member: Membership = Depends(context)):
    if member.role not in ('admin','manager','technician'): raise HTTPException(403, 'You do not have access to fault reports.')
    return member


def report_out(item: FaultReport, order: WorkOrder, machine: Machine, reporter: User):
    return {'id':item.id, 'work_order_id':item.work_order_id, 'work_order_number':order.number,
            'machine_id':item.machine_id, 'machine_name':machine.name, 'asset_code':machine.asset_code,
            'machine_archived':machine.archived, 'reporter':reporter.full_name, 'title':item.title,
            'description':item.description, 'occurred_at':item.occurred_at, 'status':item.status,
            'breakdown_id':item.breakdown_id, 'created_at':item.created_at, 'reviewed_at':item.reviewed_at}


@router.get('')
def list_reports(state: Literal['all','submitted','reviewed','converted','cancelled'] = 'all',
                 page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
                 member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    filters = [FaultReport.organization_id == member.organization_id, WorkOrder.organization_id == member.organization_id,
               Machine.organization_id == member.organization_id]
    if member.role == 'technician': filters += [FaultReport.reporter_id == member.user_id, WorkOrder.assigned_user_id == member.user_id]
    if state != 'all': filters.append(FaultReport.status == state)
    query = (select(FaultReport, WorkOrder, Machine, User).join(WorkOrder, FaultReport.work_order_id == WorkOrder.id)
             .join(Machine, FaultReport.machine_id == Machine.id).join(User, FaultReport.reporter_id == User.id).where(*filters))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(FaultReport.created_at.desc(), FaultReport.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return {'items':[report_out(*row) for row in rows], 'total':total, 'page':page, 'page_size':page_size}


@router.post('', status_code=201)
def create_report(data: FaultInput, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role != 'technician': raise HTTPException(403, 'Only technicians can submit fault reports.')
    order = db.scalar(select(WorkOrder).where(WorkOrder.id == data.work_order_id, WorkOrder.organization_id == member.organization_id,
                                               WorkOrder.assigned_user_id == member.user_id).with_for_update())
    if not order: raise HTTPException(404, 'Assigned work order not found.')
    if order.status in ('completed','cancelled'): raise HTTPException(409, 'Report faults on active assigned work orders.')
    machine = db.scalar(select(Machine).where(Machine.id == order.machine_id, Machine.organization_id == member.organization_id).with_for_update())
    if not machine or machine.archived: raise HTTPException(409, 'The machine is unavailable or archived.')
    item = FaultReport(organization_id=member.organization_id, reporter_id=member.user_id, machine_id=machine.id,
                       status='submitted', **data.model_dump())
    db.add(item); db.commit(); db.refresh(item)
    return report_out(item, order, machine, db.get(User, member.user_id))


def find_report(identifier: int, member: Membership, db: Session):
    item = db.scalar(select(FaultReport).where(FaultReport.id == identifier, FaultReport.organization_id == member.organization_id).with_for_update())
    if not item: raise HTTPException(404, 'Fault report not found.')
    return item


@router.post('/{identifier}/cancel')
def cancel_report(identifier: int, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role != 'technician': raise HTTPException(403, 'Only the reporting technician can cancel.')
    item = find_report(identifier, member, db)
    order = db.scalar(select(WorkOrder).where(WorkOrder.id == item.work_order_id, WorkOrder.organization_id == member.organization_id,
                                               WorkOrder.assigned_user_id == member.user_id).with_for_update())
    if item.reporter_id != member.user_id or not order: raise HTTPException(404, 'Fault report not found.')
    if item.status != 'submitted': raise HTTPException(409, 'Only submitted reports can be cancelled.')
    item.status = 'cancelled'; db.commit(); return {'message':'Fault report cancelled.'}


@router.post('/{identifier}/review')
def review_report(identifier: int, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role not in ('admin','manager'): raise HTTPException(403, 'Manager or admin access required.')
    item = find_report(identifier, member, db)
    if item.status != 'submitted': raise HTTPException(409, 'Only submitted reports can be reviewed.')
    item.status = 'reviewed'; item.reviewed_at = now(); item.reviewed_by_id = member.user_id
    db.commit(); return {'message':'Fault report marked reviewed.'}


@router.post('/{identifier}/breakdown', status_code=201)
def create_breakdown(identifier: int, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role not in ('admin','manager'): raise HTTPException(403, 'Manager or admin access required.')
    item = find_report(identifier, member, db)
    if item.status not in ('submitted','reviewed'): raise HTTPException(409, 'This report cannot be converted.')
    order = db.scalar(select(WorkOrder).where(WorkOrder.id == item.work_order_id, WorkOrder.organization_id == member.organization_id).with_for_update())
    machine = db.scalar(select(Machine).where(Machine.id == item.machine_id, Machine.organization_id == member.organization_id).with_for_update())
    if not order or order.machine_id != item.machine_id or not machine or machine.archived:
        raise HTTPException(409, 'The linked machine or work order is unavailable.')
    breakdown = Breakdown(organization_id=member.organization_id, machine_id=machine.id, created_by_id=member.user_id,
                          work_order_id=order.id, title=item.title, description=item.description, started_at=item.occurred_at)
    db.add(breakdown); db.flush()
    item.breakdown_id = breakdown.id; item.status = 'converted'; item.reviewed_at = now(); item.reviewed_by_id = member.user_id
    db.commit(); return {'message':'Breakdown created from fault report.', 'breakdown_id':breakdown.id}
