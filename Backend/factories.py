"""Organization factory register; existing machine location text is retained."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, db_session
from machines import Machine
from organizations import Membership, context

router = APIRouter(prefix='/api/factories', tags=['factories'])


class Factory(Base):
    __tablename__ = 'factories'
    __table_args__ = (UniqueConstraint('organization_id', 'code', name='uq_factory_org_code'),
                      UniqueConstraint('organization_id', 'id', name='uq_factory_org_id'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    code: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(150))
    address: Mapped[str | None] = mapped_column(String(500))
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class FactoryInput(BaseModel):
    model_config = {'extra':'forbid'}
    code: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]*$')
    name: str = Field(min_length=1, max_length=150)
    address: str | None = Field(default=None, max_length=500)

    @field_validator('code','name',mode='before')
    @classmethod
    def trim(cls, value): return value.strip() if isinstance(value,str) else value

    @field_validator('code')
    @classmethod
    def normalize(cls, value): return value.upper()

    @field_validator('address',mode='before')
    @classmethod
    def clean_address(cls, value): return (value.strip() or None) if isinstance(value,str) else value


def reader(member: Membership = Depends(context)):
    if member.role not in ('admin','manager'): raise HTTPException(403, 'Manager or admin access required.')
    return member


def administrator(member: Membership = Depends(reader)):
    if member.role != 'admin': raise HTTPException(403, 'Admin access required.')
    return member


def output(factory: Factory, machine_count: int):
    return {'id':factory.id,'code':factory.code,'name':factory.name,'address':factory.address,
            'archived':factory.archived,'active_machine_count':machine_count,'created_at':factory.created_at,'updated_at':factory.updated_at}


def find_factory(identifier: int, member: Membership, db: Session, lock: bool = False):
    query = select(Factory).where(Factory.id == identifier, Factory.organization_id == member.organization_id)
    factory = db.scalar(query.with_for_update() if lock else query)
    if not factory: raise HTTPException(404, 'Factory not found.')
    return factory


def count_machines(factory: Factory, db: Session):
    return db.scalar(select(func.count()).select_from(Machine).where(Machine.organization_id == factory.organization_id,
                     Machine.factory_id == factory.id, Machine.archived.is_(False))) or 0


def save(db: Session):
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'This factory code already exists in your organization.')


@router.get('')
def list_factories(search: str = Query('',max_length=150), state: Literal['active','archived']='active',
                   page: int = Query(1,ge=1,le=100000), page_size: int = Query(20,ge=1,le=100),
                   member: Membership = Depends(reader), db: Session = Depends(db_session)):
    filters = [Factory.organization_id == member.organization_id, Factory.archived.is_(state == 'archived')]
    if search.strip():
        term=search.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        filters.append(or_(Factory.name.ilike(f'%{term}%',escape='\\'),Factory.code.ilike(f'%{term}%',escape='\\')))
    total=db.scalar(select(func.count()).select_from(Factory).where(*filters)) or 0
    machine_count=(select(func.count()).select_from(Machine).where(Machine.organization_id==Factory.organization_id,
                   Machine.factory_id==Factory.id,Machine.archived.is_(False)).correlate(Factory).scalar_subquery())
    rows=db.execute(select(Factory,machine_count).where(*filters).order_by(Factory.name,Factory.id).offset((page-1)*page_size).limit(page_size)).all()
    return {'items':[output(factory,count) for factory,count in rows],'total':total,'page':page,'page_size':page_size}


@router.post('',status_code=201)
def create_factory(data: FactoryInput, member: Membership = Depends(administrator), db: Session = Depends(db_session)):
    factory=Factory(organization_id=member.organization_id,**data.model_dump())
    db.add(factory);save(db);db.refresh(factory);return output(factory,0)


@router.put('/{identifier}')
def update_factory(identifier:int,data:FactoryInput,member:Membership=Depends(administrator),db:Session=Depends(db_session)):
    factory=find_factory(identifier,member,db,lock=True)
    if factory.archived: raise HTTPException(409,'Restore this factory before editing it.')
    for key,value in data.model_dump().items(): setattr(factory,key,value)
    save(db);db.refresh(factory);return output(factory,count_machines(factory,db))


@router.post('/{identifier}/archive')
def archive_factory(identifier:int,member:Membership=Depends(administrator),db:Session=Depends(db_session)):
    factory=find_factory(identifier,member,db,lock=True)
    if count_machines(factory,db): raise HTTPException(409,'Move or archive active machines before archiving this factory.')
    factory.archived=True;db.commit();db.refresh(factory);return output(factory,0)


@router.post('/{identifier}/restore')
def restore_factory(identifier:int,member:Membership=Depends(administrator),db:Session=Depends(db_session)):
    factory=find_factory(identifier,member,db,lock=True);factory.archived=False;db.commit();db.refresh(factory)
    return output(factory,count_machines(factory,db))
