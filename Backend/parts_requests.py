"""Technician parts requests and atomic manager issue from inventory."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from inventory import InventoryPart, StockMovement
from main import Base, User, db_session, now
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/parts-requests', tags=['parts requests'])


class PartsRequest(Base):
    __tablename__ = 'parts_requests'
    __table_args__ = (CheckConstraint('quantity > 0', name='ck_parts_request_quantity'),
                      CheckConstraint("status IN ('pending','fulfilled','rejected','cancelled')", name='ck_parts_request_status'),
                      CheckConstraint("(status = 'fulfilled') = (stock_movement_id IS NOT NULL)", name='ck_parts_request_movement'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    work_order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id', ondelete='RESTRICT'))
    part_id: Mapped[int] = mapped_column(ForeignKey('inventory_parts.id', ondelete='RESTRICT'))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default='pending')
    stock_movement_id: Mapped[int | None] = mapped_column(ForeignKey('stock_movements.id', ondelete='RESTRICT'), unique=True)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RequestInput(BaseModel):
    model_config = {'extra': 'forbid'}
    work_order_id: int = Field(gt=0)
    part_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator('notes', mode='before')
    @classmethod
    def trim_notes(cls, value): return (value.strip() or None) if isinstance(value, str) else value


def allowed(member: Membership = Depends(context)):
    if member.role not in ('admin', 'manager', 'technician'):
        raise HTTPException(403, 'You do not have access to parts requests.')
    return member


def output(item: PartsRequest, part: InventoryPart, order: WorkOrder, requester: User):
    return {'id': item.id, 'work_order_id': item.work_order_id, 'work_order_number': order.number,
            'work_order_title': order.title, 'part_id': item.part_id, 'part_code': part.code, 'part_name': part.name,
            'part_unit': part.unit, 'part_archived': part.archived, 'requester': requester.full_name,
            'quantity': str(item.quantity), 'notes': item.notes, 'status': item.status,
            'created_at': item.created_at, 'decided_at': item.decided_at}


@router.get('/parts')
def available_parts(search: str = Query('', max_length=160), page: int = Query(1, ge=1, le=100000),
                    page_size: int = Query(20, ge=1, le=100), member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    from sqlalchemy import or_
    filters = [InventoryPart.organization_id == member.organization_id, InventoryPart.archived.is_(False)]
    if search.strip():
        term = search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        filters.append(or_(InventoryPart.name.ilike(f'%{term}%', escape='\\'), InventoryPart.code.ilike(f'%{term}%', escape='\\')))
    total = db.scalar(select(func.count()).select_from(InventoryPart).where(*filters)) or 0
    rows = db.scalars(select(InventoryPart).where(*filters).order_by(InventoryPart.name, InventoryPart.id).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [{'id': p.id, 'name': p.name, 'code': p.code, 'unit': p.unit} for p in rows], 'total': total, 'page': page, 'page_size': page_size}


@router.get('')
def list_requests(state: Literal['all','pending','fulfilled','rejected','cancelled'] = 'all',
                  page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
                  member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    filters = [PartsRequest.organization_id == member.organization_id, WorkOrder.organization_id == member.organization_id,
               InventoryPart.organization_id == member.organization_id]
    if member.role == 'technician':
        filters.extend([PartsRequest.requester_id == member.user_id, WorkOrder.assigned_user_id == member.user_id])
    if state != 'all': filters.append(PartsRequest.status == state)
    query = (select(PartsRequest, InventoryPart, WorkOrder, User).join(InventoryPart, PartsRequest.part_id == InventoryPart.id)
             .join(WorkOrder, PartsRequest.work_order_id == WorkOrder.id).join(User, PartsRequest.requester_id == User.id).where(*filters))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(PartsRequest.created_at.desc(), PartsRequest.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [output(*row) for row in rows], 'total': total, 'page': page, 'page_size': page_size}


@router.post('', status_code=201)
def create_request(data: RequestInput, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role != 'technician': raise HTTPException(403, 'Only technicians can request parts.')
    order = db.scalar(select(WorkOrder).where(WorkOrder.id == data.work_order_id, WorkOrder.organization_id == member.organization_id,
                                               WorkOrder.assigned_user_id == member.user_id).with_for_update())
    if not order: raise HTTPException(404, 'Assigned work order not found.')
    if order.status in ('completed', 'cancelled'): raise HTTPException(409, 'Parts cannot be requested for closed work orders.')
    part = db.scalar(select(InventoryPart).where(InventoryPart.id == data.part_id, InventoryPart.organization_id == member.organization_id).with_for_update())
    if not part or part.archived: raise HTTPException(404, 'Active part not found.')
    item = PartsRequest(organization_id=member.organization_id, requester_id=member.user_id, status='pending', **data.model_dump())
    db.add(item); db.commit(); db.refresh(item)
    return output(item, part, order, db.get(User, member.user_id))


def find_request(identifier: int, member: Membership, db: Session):
    item = db.scalar(select(PartsRequest).where(PartsRequest.id == identifier, PartsRequest.organization_id == member.organization_id).with_for_update())
    if not item: raise HTTPException(404, 'Parts request not found.')
    return item


@router.post('/{identifier}/cancel')
def cancel_request(identifier: int, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role != 'technician': raise HTTPException(403, 'Only the requesting technician can cancel.')
    item = find_request(identifier, member, db)
    order = db.scalar(select(WorkOrder).where(WorkOrder.id == item.work_order_id, WorkOrder.organization_id == member.organization_id,
                                               WorkOrder.assigned_user_id == member.user_id).with_for_update())
    if item.requester_id != member.user_id or not order: raise HTTPException(404, 'Parts request not found.')
    if item.status != 'pending': raise HTTPException(409, 'Only pending requests can be cancelled.')
    item.status = 'cancelled'; item.decided_at = now(); item.decided_by_id = member.user_id
    db.commit(); return {'message': 'Parts request cancelled.'}


@router.post('/{identifier}/reject')
def reject_request(identifier: int, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager'): raise HTTPException(403, 'Manager or admin access required.')
    item = find_request(identifier, member, db)
    if item.status != 'pending': raise HTTPException(409, 'Only pending requests can be rejected.')
    item.status = 'rejected'; item.decided_at = now(); item.decided_by_id = member.user_id
    db.commit(); return {'message': 'Parts request rejected.'}


@router.post('/{identifier}/issue')
def issue_request(identifier: int, member: Membership = Depends(allowed), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager'): raise HTTPException(403, 'Manager or admin access required.')
    item = find_request(identifier, member, db)
    if item.status != 'pending': raise HTTPException(409, 'Only pending requests can be issued.')
    order = db.scalar(select(WorkOrder).where(WorkOrder.id == item.work_order_id, WorkOrder.organization_id == member.organization_id).with_for_update())
    if not order or order.status in ('completed','cancelled') or order.assigned_user_id != item.requester_id:
        raise HTTPException(409, 'The work order must remain active and assigned to the requesting technician.')
    technician = db.scalar(select(Membership).where(Membership.organization_id == member.organization_id, Membership.user_id == item.requester_id,
                                                    Membership.role == 'technician', Membership.active.is_(True)).with_for_update())
    if not technician: raise HTTPException(409, 'The requesting technician is no longer active.')
    part = db.scalar(select(InventoryPart).where(InventoryPart.id == item.part_id, InventoryPart.organization_id == member.organization_id).with_for_update())
    if not part or part.archived: raise HTTPException(409, 'The part is unavailable or archived.')
    if part.quantity < item.quantity: raise HTTPException(409, 'Insufficient stock. Add stock before issuing this request.')
    part.quantity -= item.quantity
    movement = StockMovement(organization_id=member.organization_id, part_id=part.id, created_by_id=member.user_id,
                             quantity_change=-item.quantity, balance_after=part.quantity, reason=f'Issued for parts request #{item.id} / {order.number}')
    db.add(movement); db.flush()
    item.stock_movement_id = movement.id
    item.status = 'fulfilled'; item.decided_at = now(); item.decided_by_id = member.user_id
    db.commit()
    return {'message': 'Parts issued and stock updated.'}
