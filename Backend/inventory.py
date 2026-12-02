"""Organization-scoped inventory with an immutable stock movement ledger."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, User, db_session
from organizations import Membership, manager

router = APIRouter(prefix='/api/inventory', tags=['inventory'])


class InventoryPart(Base):
    __tablename__ = 'inventory_parts'
    __table_args__ = (UniqueConstraint('organization_id', 'code', name='uq_inventory_org_code'),
                      CheckConstraint('quantity >= 0 AND reorder_level >= 0', name='ck_inventory_nonnegative'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    code: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(160))
    unit: Mapped[str] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class StockMovement(Base):
    __tablename__ = 'stock_movements'
    __table_args__ = (CheckConstraint('quantity_change <> 0', name='ck_stock_movement_nonzero'),
                      CheckConstraint('balance_after >= 0', name='ck_stock_movement_balance'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    part_id: Mapped[int] = mapped_column(ForeignKey('inventory_parts.id', ondelete='RESTRICT'), index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    quantity_change: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PartInput(BaseModel):
    model_config = {'extra': 'forbid'}
    code: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]*$')
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(min_length=1, max_length=40)
    description: str | None = Field(default=None, max_length=5000)
    reorder_level: Decimal = Field(default=0, ge=0, max_digits=14, decimal_places=3)

    @field_validator('code', 'name', 'unit', mode='before')
    @classmethod
    def trim(cls, value): return value.strip() if isinstance(value, str) else value

    @field_validator('code')
    @classmethod
    def uppercase(cls, value): return value.upper()

    @field_validator('description', mode='before')
    @classmethod
    def clean_description(cls, value): return (value.strip() or None) if isinstance(value, str) else value


class StockAdjustment(BaseModel):
    model_config = {'extra': 'forbid'}
    quantity_change: Decimal = Field(max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator('quantity_change')
    @classmethod
    def nonzero(cls, value):
        if not value.is_finite() or value == 0: raise ValueError('Enter a nonzero stock change.')
        return value

    @field_validator('reason', mode='before')
    @classmethod
    def trim_reason(cls, value): return value.strip() if isinstance(value, str) else value


def part_out(part: InventoryPart):
    return {'id': part.id, 'code': part.code, 'name': part.name, 'unit': part.unit,
            'description': part.description, 'quantity': str(part.quantity), 'reorder_level': str(part.reorder_level),
            'low_stock': part.quantity <= part.reorder_level, 'archived': part.archived,
            'created_at': part.created_at, 'updated_at': part.updated_at}


def find_part(identifier: int, member: Membership, db: Session, lock: bool = False):
    query = select(InventoryPart).where(InventoryPart.id == identifier, InventoryPart.organization_id == member.organization_id)
    part = db.scalar(query.with_for_update() if lock else query)
    if not part: raise HTTPException(404, 'Part not found.')
    return part


def save(db: Session):
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'This part code already exists in your organization.')


@router.get('')
def list_parts(search: str = Query('', max_length=160), state: Literal['active', 'low', 'archived'] = 'active',
               page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
               member: Membership = Depends(manager), db: Session = Depends(db_session)):
    filters = [InventoryPart.organization_id == member.organization_id, InventoryPart.archived.is_(state == 'archived')]
    if state == 'low': filters.append(InventoryPart.quantity <= InventoryPart.reorder_level)
    if search.strip():
        term = search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        filters.append(or_(InventoryPart.code.ilike(f'%{term}%', escape='\\'), InventoryPart.name.ilike(f'%{term}%', escape='\\')))
    total = db.scalar(select(func.count()).select_from(InventoryPart).where(*filters)) or 0
    rows = db.scalars(select(InventoryPart).where(*filters).order_by(InventoryPart.name, InventoryPart.id).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [part_out(part) for part in rows], 'total': total, 'page': page, 'page_size': page_size}


@router.post('', status_code=201)
def create_part(data: PartInput, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    part = InventoryPart(organization_id=member.organization_id, quantity=Decimal('0'), **data.model_dump())
    db.add(part); save(db); db.refresh(part)
    return part_out(part)


@router.get('/{identifier}')
def get_part(identifier: int, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    return part_out(find_part(identifier, member, db))


@router.put('/{identifier}')
def update_part(identifier: int, data: PartInput, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    part = find_part(identifier, member, db, lock=True)
    if part.archived: raise HTTPException(409, 'Restore this part before editing it.')
    if data.unit != part.unit and db.scalar(select(StockMovement.id).where(StockMovement.part_id == part.id).limit(1)):
        raise HTTPException(409, 'Unit cannot be changed after stock movements have been recorded.')
    for key, value in data.model_dump().items(): setattr(part, key, value)
    save(db); db.refresh(part)
    return part_out(part)


@router.post('/{identifier}/archive')
def archive_part(identifier: int, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    part = find_part(identifier, member, db, lock=True); part.archived = True
    db.commit(); db.refresh(part); return part_out(part)


@router.post('/{identifier}/restore')
def restore_part(identifier: int, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    part = find_part(identifier, member, db, lock=True); part.archived = False
    db.commit(); db.refresh(part); return part_out(part)


@router.post('/{identifier}/adjustments', status_code=201)
def adjust_stock(identifier: int, data: StockAdjustment, member: Membership = Depends(manager), db: Session = Depends(db_session)):
    part = find_part(identifier, member, db, lock=True)
    if part.archived: raise HTTPException(409, 'Restore this part before adjusting stock.')
    balance = part.quantity + data.quantity_change
    if balance < 0: raise HTTPException(400, 'Stock cannot be reduced below zero.')
    if balance > Decimal('99999999999.999'): raise HTTPException(400, 'Stock exceeds the supported quantity.')
    part.quantity = balance
    movement = StockMovement(organization_id=member.organization_id, part_id=part.id, created_by_id=member.user_id,
                             quantity_change=data.quantity_change, balance_after=balance, reason=data.reason)
    db.add(movement); db.commit(); db.refresh(movement)
    return {'id': movement.id, 'quantity_change': str(movement.quantity_change), 'balance_after': str(movement.balance_after),
            'reason': movement.reason, 'created_at': movement.created_at}


@router.get('/{identifier}/movements')
def list_movements(identifier: int, page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
                   member: Membership = Depends(manager), db: Session = Depends(db_session)):
    find_part(identifier, member, db)
    filters = [StockMovement.organization_id == member.organization_id, StockMovement.part_id == identifier]
    total = db.scalar(select(func.count()).select_from(StockMovement).where(*filters)) or 0
    rows = db.execute(select(StockMovement, User.full_name).join(User, StockMovement.created_by_id == User.id)
                      .where(*filters).order_by(StockMovement.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [{'id': row.id, 'quantity_change': str(row.quantity_change), 'balance_after': str(row.balance_after),
                       'reason': row.reason, 'created_at': row.created_at, 'created_by': name} for row, name in rows],
            'total': total, 'page': page, 'page_size': page_size}
