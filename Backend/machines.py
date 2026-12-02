from datetime import date, datetime
from io import BytesIO
import warnings
from PIL import Image, UnidentifiedImageError
from fastapi.responses import Response
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, LargeBinary, String, Text, UniqueConstraint, column, func, or_, select, table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from main import Base, User, LoginSession, aware, db_session, digest, now

router = APIRouter(prefix='/api/machines', tags=['machines'])
MachineStatus = Literal['operational', 'idle', 'maintenance', 'out_of_service']

class Machine(Base):
    __tablename__ = 'machines'
    __table_args__ = (UniqueConstraint('organization_id', 'asset_code', name='uq_machine_org_asset'), Index('ix_machines_owner_archived', 'owner_id', 'archived'), CheckConstraint("operational_status IN ('operational', 'idle', 'maintenance', 'out_of_service')", name='ck_machines_operational_status'), CheckConstraint('(archived = (archived_at IS NOT NULL))', name='ck_machines_archive_timestamp'), ForeignKeyConstraint(['organization_id','factory_id'],['factories.organization_id','factories.id'],name='fk_machine_org_factory',ondelete='RESTRICT'))
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False, index=True)
    factory_id: Mapped[int | None] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    asset_code: Mapped[str] = mapped_column(String(80), nullable=False)
    machine_type: Mapped[str] = mapped_column(String(100), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(150))
    model_number: Mapped[str | None] = mapped_column(String(100))
    serial_number: Mapped[str | None] = mapped_column(String(100))
    installation_date: Mapped[date | None] = mapped_column(Date)
    location: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str | None] = mapped_column(String(150))
    operational_status: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class MachineImage(Base):
    __tablename__ = 'machine_images'
    __table_args__ = (CheckConstraint("content_type IN ('image/jpeg', 'image/png', 'image/webp')", name='ck_machine_images_content_type'),)
    machine_id: Mapped[int] = mapped_column(ForeignKey('machines.id', ondelete='CASCADE'), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(30), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

class MachineInput(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    name: str = Field(min_length=1, max_length=150)
    asset_code: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]*$')
    machine_type: str = Field(min_length=1, max_length=100)
    manufacturer: str | None = Field(default=None, max_length=150)
    model_number: str | None = Field(default=None, max_length=100)
    serial_number: str | None = Field(default=None, max_length=100)
    installation_date: date | None = None
    location: str = Field(min_length=1, max_length=150)
    factory_id: int | None = Field(default=None, gt=0)
    department: str | None = Field(default=None, max_length=150)
    operational_status: MachineStatus
    description: str | None = Field(default=None, max_length=3000)
    @field_validator('name', 'asset_code', 'machine_type', 'location', mode='before')
    @classmethod
    def trim_required(cls, value):
        if isinstance(value, str): return value.strip()
        return value
    @field_validator('manufacturer', 'model_number', 'serial_number', 'department', 'description', mode='before')
    @classmethod
    def trim_optional(cls, value):
        if isinstance(value, str): return value.strip() or None
        return value
    @field_validator('asset_code')
    @classmethod
    def normalize_asset(cls, value): return value.upper()

from sqlalchemy.orm import column_property
Machine.has_image = column_property(select(func.count(MachineImage.machine_id) > 0).where(MachineImage.machine_id == Machine.id).correlate_except(MachineImage).scalar_subquery())
factory_table = table('factories', column('id', Integer), column('name', String))
Machine.factory_name = column_property(select(factory_table.c.name).where(factory_table.c.id == Machine.factory_id).correlate_except(factory_table).scalar_subquery())

class MachineOut(MachineInput):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())
    id: int
    archived: bool
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    has_image: bool = False
    factory_name: str | None = None

class MachinePage(BaseModel):
    items: list[MachineOut]
    total: int
    page: int
    page_size: int

def current_user(request: Request, db: Session = Depends(db_session)) -> User:
    token = request.cookies.get('smartmaint_session')
    active = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest(token))) if token else None
    if not active or not active.selected_role or aware(active.expires) <= now(): raise HTTPException(401, 'Not signed in.')
    user = db.get(User, active.user_id)
    if not user or not user.verified: raise HTTPException(401, 'Not signed in.')
    from organizations import Membership
    if not db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.role == active.selected_role, Membership.active.is_(True))): raise HTTPException(401, 'Your access has changed. Please sign in again.')
    return user

def scoped_user(request: Request, user: User = Depends(current_user), db: Session = Depends(db_session)) -> User:
    from organizations import resolve_membership
    membership = resolve_membership(request, user, db)
    if request.method != 'GET' and membership.role not in ('admin','manager'):
        raise HTTPException(403, 'Manager or admin access required.')
    user._organization_id = membership.organization_id
    user._membership_role = membership.role
    return user

def owned_machine(machine_id: int, user: User, db: Session, lock: bool = False) -> Machine:
    query = select(Machine).where(Machine.id == machine_id, Machine.organization_id == user._organization_id)
    if user._membership_role == 'technician':
        from work_orders import WorkOrder
        query = query.where(Machine.id.in_(select(WorkOrder.machine_id).where(WorkOrder.organization_id == user._organization_id, WorkOrder.assigned_user_id == user.id)))
    machine = db.scalar(query.with_for_update() if lock else query)
    if not machine: raise HTTPException(404, 'Machine not found.')
    return machine

def save(db: Session):
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Asset code already exists for this organization.')

def validate_factory(identifier: int, user: User, db: Session):
    from factories import Factory
    factory = db.scalar(select(Factory).where(Factory.id == identifier, Factory.organization_id == user._organization_id).with_for_update())
    if not factory: raise HTTPException(404, 'Factory not found.')
    if factory.archived: raise HTTPException(409, 'Select an active factory.')

@router.get('', response_model=MachinePage)
def list_machines(search: str = Query('', max_length=150), operational_status: MachineStatus | None = None, archived: bool = False, page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100), user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    filters = [Machine.organization_id == user._organization_id, Machine.archived == archived]
    if user._membership_role == 'technician':
        from work_orders import WorkOrder
        filters.append(Machine.id.in_(select(WorkOrder.machine_id).where(WorkOrder.organization_id == user._organization_id, WorkOrder.assigned_user_id == user.id)))
    if operational_status: filters.append(Machine.operational_status == operational_status)
    if search.strip():
        term = search.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        filters.append(or_(*(column.ilike(f'%{term}%', escape='\\') for column in (Machine.name, Machine.asset_code, Machine.machine_type, Machine.location))))
    total = db.scalar(select(func.count()).select_from(Machine).where(*filters)) or 0
    items = db.scalars(select(Machine).where(*filters).order_by(Machine.created_at.desc(), Machine.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return MachinePage(items=items, total=total, page=page, page_size=page_size)

@router.post('', response_model=MachineOut, status_code=status.HTTP_201_CREATED)
def create_machine(data: MachineInput, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    if data.factory_id is not None: validate_factory(data.factory_id, user, db)
    machine = Machine(owner_id=user.id, organization_id=user._organization_id, **data.model_dump())
    db.add(machine); save(db); db.refresh(machine)
    return machine

@router.get('/{machine_id}', response_model=MachineOut)
def get_machine(machine_id: int, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    return owned_machine(machine_id, user, db)

@router.put('/{machine_id}', response_model=MachineOut)
def update_machine(machine_id: int, data: MachineInput, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    machine = owned_machine(machine_id, user, db, lock=True)
    if machine.archived: raise HTTPException(409, 'Archived machines cannot be edited.')
    values = data.model_dump()
    if 'factory_id' not in data.model_fields_set: values.pop('factory_id')
    elif data.factory_id is not None: validate_factory(data.factory_id, user, db)
    for key, value in values.items(): setattr(machine, key, value)
    save(db); db.refresh(machine)
    return machine

@router.post('/{machine_id}/archive', response_model=MachineOut)
def archive_machine(machine_id: int, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    machine = owned_machine(machine_id, user, db, lock=True)
    if not machine.archived: machine.archived, machine.archived_at = True, now()
    save(db); db.refresh(machine)
    return machine


MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
IMAGE_FORMATS = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}

@router.put('/{machine_id}/image')
async def upload_machine_image(machine_id: int, request: Request, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    machine = owned_machine(machine_id, user, db, lock=True)
    if machine.archived: raise HTTPException(409, 'Archived machines cannot be edited.')
    content_type = request.headers.get('content-type', '').split(';', 1)[0].lower()
    if content_type not in IMAGE_FORMATS.values(): raise HTTPException(415, 'Choose a JPEG, PNG, or WebP image.')
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_IMAGE_BYTES: raise HTTPException(413, 'Image must be 5 MB or smaller.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                if image.width * image.height > MAX_IMAGE_PIXELS: raise ValueError('Image dimensions are too large')
                if IMAGE_FORMATS.get(image.format) != content_type: raise ValueError('Image format does not match content type')
                image.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(400, 'Image is invalid, unsupported, or too large in dimensions.')
    existing = db.get(MachineImage, machine_id)
    if existing: existing.data, existing.content_type = bytes(content), content_type
    else: db.add(MachineImage(machine_id=machine_id, data=bytes(content), content_type=content_type))
    save(db)
    return {'message': 'Image saved.'}

@router.get('/{machine_id}/image')
def get_machine_image(machine_id: int, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    owned_machine(machine_id, user, db)
    image = db.get(MachineImage, machine_id)
    if not image: raise HTTPException(404, 'Image not found.')
    return Response(content=image.data, media_type=image.content_type, headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})

@router.delete('/{machine_id}/image', status_code=204)
def delete_machine_image(machine_id: int, user: User = Depends(scoped_user), db: Session = Depends(db_session)):
    machine = owned_machine(machine_id, user, db, lock=True)
    if machine.archived: raise HTTPException(409, 'Archived machines cannot be edited.')
    image = db.get(MachineImage, machine_id)
    if image: db.delete(image); db.commit()
    return Response(status_code=204)
