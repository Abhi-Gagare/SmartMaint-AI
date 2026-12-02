from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from main import Base, User, db_session
from machines import Machine
from organizations import Membership, context, manager

router = APIRouter(prefix='/api/work-orders', tags=['work orders'])
Priority = Literal['low', 'medium', 'high', 'critical']
OrderType = Literal['preventive', 'corrective', 'inspection', 'emergency']
OrderStatus = Literal['open', 'assigned', 'in_progress', 'on_hold', 'completed', 'cancelled']

class WorkOrder(Base):
    __tablename__ = 'work_orders'
    __table_args__ = (
        CheckConstraint("priority IN ('low','medium','high','critical')", name='ck_work_order_priority'),
        CheckConstraint("order_type IN ('preventive','corrective','inspection','emergency')", name='ck_work_order_type'),
        CheckConstraint("status IN ('open','assigned','in_progress','on_hold','completed','cancelled')", name='ck_work_order_status'),
        CheckConstraint('labor_hours >= 0 AND repair_cost >= 0', name='ck_work_order_nonnegative'),
        Index('ix_work_orders_owner_created', 'owner_id', 'created_at'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False, index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey('machines.id', ondelete='RESTRICT'), nullable=False)
    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)
    order_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    checklist: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    technician_notes: Mapped[str | None] = mapped_column(Text)
    labor_hours: Mapped[Decimal] = mapped_column(Numeric(10,2), default=0, nullable=False)
    repair_cost: Mapped[Decimal] = mapped_column(Numeric(12,2), default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class CheckItem(BaseModel):
    text: str = Field(min_length=1, max_length=250)
    completed: bool = False
    @field_validator('text', mode='before')
    @classmethod
    def trim(cls, v): return v.strip() if isinstance(v, str) else v

class WorkOrderInput(BaseModel):
    machine_id: int = Field(gt=0)
    assigned_user_id: int | None = Field(default=None, gt=0)
    title: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    priority: Priority = 'medium'
    order_type: OrderType
    status: OrderStatus = 'open'
    due_date: date | None = None
    checklist: list[CheckItem] = Field(default_factory=list, max_length=100)
    technician_notes: str | None = Field(default=None, max_length=10000)
    labor_hours: Decimal = Field(default=0, ge=0, max_digits=10, decimal_places=2)
    repair_cost: Decimal = Field(default=0, ge=0, max_digits=12, decimal_places=2)
    @field_validator('title', mode='before')
    @classmethod
    def title_trim(cls, v): return v.strip() if isinstance(v, str) else v
    @field_validator('description', 'technician_notes', mode='before')
    @classmethod
    def optional_trim(cls, v): return (v.strip() or None) if isinstance(v, str) else v

class WorkOrderOut(WorkOrderInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    assigned_user_id: int | None
    created_at: datetime
    updated_at: datetime
    machine_name: str
    machine_asset_code: str
    assigned_user_name: str | None = None

class WorkOrderPage(BaseModel):
    items: list[WorkOrderOut]
    total: int
    page: int
    page_size: int

def owned_order(order_id: int, member: Membership, db: Session, lock: bool = False):
    query = select(WorkOrder).where(WorkOrder.id == order_id, WorkOrder.organization_id == member.organization_id)
    if member.role == 'technician': query = query.where(WorkOrder.assigned_user_id == member.user_id)
    order = db.scalar(query.with_for_update() if lock else query)
    if not order: raise HTTPException(404, 'Work order not found.')
    return order

def order_out(order: WorkOrder, db: Session) -> WorkOrderOut:
    machine = db.get(Machine, order.machine_id)
    assignee = db.get(User, order.assigned_user_id) if order.assigned_user_id else None
    return WorkOrderOut.model_validate({**{field: getattr(order, field) for field in WorkOrderOut.model_fields if field not in ('machine_name', 'machine_asset_code', 'assigned_user_name')}, 'machine_name': machine.name, 'machine_asset_code': machine.asset_code, 'assigned_user_name': assignee.full_name if assignee else None})

def validate_order(data: WorkOrderInput, member: Membership, db: Session, existing: WorkOrder | None = None):
    machine = db.scalar(select(Machine).where(Machine.id == data.machine_id, Machine.organization_id == member.organization_id))
    if not machine: raise HTTPException(404, 'Machine not found.')
    if machine.archived and (not existing or existing.machine_id != machine.id): raise HTTPException(400, 'Select an active machine.')
    if data.assigned_user_id is not None:
        tech = db.scalar(select(Membership).where(Membership.organization_id == member.organization_id, Membership.user_id == data.assigned_user_id, Membership.role == 'technician', Membership.active.is_(True)))
        if not tech: raise HTTPException(400, 'Select an authorized technician in this organization.')
    if data.status == 'assigned' and data.assigned_user_id is None: raise HTTPException(400, 'Assigned work orders require a technician.')

def save(db: Session):
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Unable to save work order due to a conflicting record.')

@router.get('/stats')
def stats(member: Membership = Depends(context), db: Session = Depends(db_session)):
    query = select(WorkOrder.status, func.count()).where(WorkOrder.organization_id == member.organization_id)
    if member.role == 'technician': query = query.where(WorkOrder.assigned_user_id == member.user_id)
    rows = db.execute(query.group_by(WorkOrder.status)).all()
    counts = {key: 0 for key in ('open', 'assigned', 'in_progress', 'on_hold', 'completed', 'cancelled')}
    counts.update(dict(rows))
    return {'total': sum(counts.values()), **counts}

@router.get('', response_model=WorkOrderPage)
def list_orders(search: str = Query('', max_length=160), status: OrderStatus | None = None, priority: Priority | None = None, order_type: OrderType | None = None, due_date: date | None = None, machine_id: int | None = Query(None, gt=0), active_only: bool = False, page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100), member: Membership = Depends(context), db: Session = Depends(db_session)):
    conditions = [WorkOrder.organization_id == member.organization_id]
    if member.role == 'technician': conditions.append(WorkOrder.assigned_user_id == member.user_id)
    if status: conditions.append(WorkOrder.status == status)
    if priority: conditions.append(WorkOrder.priority == priority)
    if order_type: conditions.append(WorkOrder.order_type == order_type)
    if due_date: conditions.append(WorkOrder.due_date == due_date)
    if machine_id: conditions.append(WorkOrder.machine_id == machine_id)
    if active_only: conditions.append(WorkOrder.status.not_in(('completed', 'cancelled')))
    if search.strip():
        term = search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        conditions.append(or_(WorkOrder.title.ilike(f'%{term}%', escape='\\'), WorkOrder.number.ilike(f'%{term}%', escape='\\'), Machine.name.ilike(f'%{term}%', escape='\\'), Machine.asset_code.ilike(f'%{term}%', escape='\\')))
    query = select(WorkOrder).join(Machine, Machine.id == WorkOrder.machine_id).where(*conditions)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    orders = db.scalars(query.order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return WorkOrderPage(items=[order_out(order, db) for order in orders], total=total, page=page, page_size=page_size)

@router.post('', response_model=WorkOrderOut, status_code=201)
def create_order(data: WorkOrderInput, member: Membership = Depends(context), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager'): raise HTTPException(403, 'Manager or admin access required.')
    validate_order(data, member, db)
    order = WorkOrder(owner_id=member.user_id, organization_id=member.organization_id, number='WO-'+uuid4().hex.upper(), **data.model_dump(mode='json', exclude={'labor_hours','repair_cost','due_date'}), labor_hours=data.labor_hours, repair_cost=data.repair_cost, due_date=data.due_date)
    db.add(order); save(db); db.refresh(order)
    return order_out(order, db)

@router.get('/{order_id}', response_model=WorkOrderOut)
def get_order(order_id: int, member: Membership = Depends(context), db: Session = Depends(db_session)):
    return order_out(owned_order(order_id, member, db), db)

@router.put('/{order_id}', response_model=WorkOrderOut)
def update_order(order_id: int, data: WorkOrderInput, member: Membership = Depends(context), db: Session = Depends(db_session)):
    order = owned_order(order_id, member, db, lock=True)
    if member.role not in ('admin', 'manager'):
        if member.role != 'technician' or order.assigned_user_id != member.user_id: raise HTTPException(403, 'Not authorized to update this work order.')
        if any(getattr(data, field) != getattr(order, field) for field in ('machine_id','assigned_user_id','title','description','priority','order_type','due_date')): raise HTTPException(403, 'Only a manager can change assignment or planning details.')
    if data.machine_id != order.machine_id:
        from breakdowns import Breakdown
        if db.scalar(select(Breakdown.id).where(Breakdown.work_order_id == order.id).limit(1)):
            raise HTTPException(409, 'This work order is linked to a breakdown. Remove that link before changing its machine.')
        from fault_reports import FaultReport
        if db.scalar(select(FaultReport.id).where(FaultReport.work_order_id == order.id).limit(1)):
            raise HTTPException(409, 'This work order has fault-report history. Create a separate work order for another machine.')
    validate_order(data, member, db, order)
    values = data.model_dump(mode='json', exclude={'labor_hours','repair_cost'})
    values.update(labor_hours=data.labor_hours, repair_cost=data.repair_cost, due_date=data.due_date)
    for key, value in values.items(): setattr(order, key, value)
    save(db); db.refresh(order)
    return order_out(order, db)
