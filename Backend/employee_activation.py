from datetime import datetime, timedelta
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import DateTime, ForeignKey, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from main import Base, User, aware, db_session, digest, hash_password, now, send_email, settings
from machines import current_user
from invitation_mail import send_employee_welcome
from organizations import Organization, Membership, admin

router = APIRouter(prefix='/api/employee-activations', tags=['employee activation'])
class EmployeeActivation(Base):
    __tablename__='employee_activations'
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id',ondelete='CASCADE'),nullable=False)
    invited_by: Mapped[int] = mapped_column(ForeignKey('users.id',ondelete='RESTRICT'),nullable=False)
    email: Mapped[str] = mapped_column(String(320),nullable=False)
    full_name: Mapped[str] = mapped_column(String(150),nullable=False)
    role: Mapped[str] = mapped_column(String(20),nullable=False)
    department: Mapped[str | None] = mapped_column(String(150))
    token_hash: Mapped[str] = mapped_column(String(64),nullable=False,unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class InviteEmployee(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1,max_length=150)
    role: str
    department: str | None = Field(default=None,max_length=150)
    @field_validator('full_name',mode='before')
    @classmethod
    def clean_name(cls,v): return v.strip() if isinstance(v,str) else v
class ActivationRequest(BaseModel):
    token: str = Field(min_length=32,max_length=200)
    password: str | None = Field(default=None,min_length=8,max_length=128)
    @field_validator('password')
    @classmethod
    def strong(cls,v):
        if v is not None and not (any(c.islower() for c in v) and any(c.isupper() for c in v) and any(c.isdigit() for c in v) and any(not c.isalnum() for c in v)):
            raise ValueError('Password must include upper and lower case letters, a number, and a special character.')
        return v

def find_activation(token: str, db: Session, lock: bool = False):
    query=select(EmployeeActivation).where(EmployeeActivation.token_hash==digest('activation:'+token))
    item=db.scalar(query.with_for_update() if lock else query)
    if not item or item.used_at or item.revoked_at or aware(item.expires_at) <= now(): raise HTTPException(400,'Activation link is invalid or expired.')
    actor=db.scalar(select(Membership).where(Membership.organization_id==item.organization_id,Membership.user_id==item.invited_by,Membership.role=='admin',Membership.active.is_(True)))
    if not actor: raise HTTPException(400,'Activation link is invalid or expired.')
    return item

@router.post('/invite')
def invite(data:InviteEmployee, actor:Membership=Depends(admin), db:Session=Depends(db_session)):
    db.scalar(select(Organization).where(Organization.id==actor.organization_id).with_for_update())
    db.refresh(actor)
    if not actor.active or actor.role != 'admin': raise HTTPException(403,'Admin access required.')
    if data.role not in ('manager','technician','viewer'): raise HTTPException(422,'Select Manager, Technician, or Viewer.')
    email=str(data.email).lower()
    if email == db.get(User,actor.user_id).email: raise HTTPException(400,'You cannot invite yourself.')
    existing=db.scalar(select(User).where(User.email==email))
    if existing and db.scalar(select(Membership).where(Membership.organization_id==actor.organization_id,Membership.user_id==existing.id)): raise HTTPException(409,'This person is already a member.')
    old=db.scalars(select(EmployeeActivation).where(EmployeeActivation.organization_id==actor.organization_id,EmployeeActivation.email==email,EmployeeActivation.used_at.is_(None),EmployeeActivation.revoked_at.is_(None)).with_for_update()).all()
    for record in old: record.revoked_at=now()
    token=secrets.token_urlsafe(32)
    item=EmployeeActivation(organization_id=actor.organization_id,invited_by=actor.user_id,email=email,full_name=data.full_name,role=data.role,department=(data.department or '').strip() or None,token_hash=digest('activation:'+token),expires_at=now()+timedelta(hours=24))
    db.add(item)
    org=db.get(Organization,actor.organization_id)
    link=f'{settings.frontend_origin.rstrip("/")}/activate#{token}'
    body=f'Hello {data.full_name},\n\nYou have been invited to join {org.name} on SmartMaint AI as {data.role}.\n\nOpen this one-time activation link within 24 hours:\n{link}\n\nIf you already have an account, sign in first and then reopen the link. If you did not expect this invitation, ignore this message.\n\nThe SmartMaint AI team'
    try:
        db.flush(); send_email(email,'Your SmartMaint AI invitation',body); db.commit()
    except Exception:
        db.rollback(); raise HTTPException(503,'Could not send the invitation. Please try again later.')
    return {'message':'Invitation sent.'}

@router.get('/pending')
def pending(actor:Membership=Depends(admin),db:Session=Depends(db_session)):
    items=db.scalars(select(EmployeeActivation).where(EmployeeActivation.organization_id==actor.organization_id,EmployeeActivation.used_at.is_(None),EmployeeActivation.revoked_at.is_(None)).order_by(EmployeeActivation.id.desc())).all()
    return [{'id':i.id,'email':i.email,'full_name':i.full_name,'role':i.role,'expires_at':i.expires_at} for i in items]

@router.delete('/pending/{item_id}')
def revoke(item_id:int,actor:Membership=Depends(admin),db:Session=Depends(db_session)):
    item=db.scalar(select(EmployeeActivation).where(EmployeeActivation.id==item_id,EmployeeActivation.organization_id==actor.organization_id,EmployeeActivation.used_at.is_(None),EmployeeActivation.revoked_at.is_(None)).with_for_update())
    if not item: raise HTTPException(404,'Invitation not found.')
    item.revoked_at=now();db.commit();return {'message':'Invitation revoked.'}

@router.post('/inspect')
def inspect(data:ActivationRequest,db:Session=Depends(db_session)):
    item=find_activation(data.token,db);existing=db.scalar(select(User).where(User.email==item.email))
    return {'organization':db.get(Organization,item.organization_id).name,'role':item.role,'existing_account':bool(existing and existing.verified)}

@router.post('/activate')
def activate(data:ActivationRequest, request:Request, db:Session=Depends(db_session)):
    preliminary=find_activation(data.token,db)
    db.scalar(select(Organization).where(Organization.id==preliminary.organization_id).with_for_update())
    item=find_activation(data.token,db,lock=True)
    user=db.scalar(select(User).where(User.email==item.email).with_for_update())
    if user and user.verified:
        try: signed_in = current_user(request, db)
        except HTTPException: raise HTTPException(401,'Sign in to the invited account, then reopen this link.')
        if signed_in.id != user.id: raise HTTPException(401,'Sign in to the invited account, then reopen this link.')
    elif user:
        if not data.password: raise HTTPException(422,'Choose a password to activate your account.')
        user.password_hash = hash_password(data.password)
        user.verified = True
        user.code_hash = None
        user.code_expires = None
    else:
        if not data.password: raise HTTPException(422,'Choose a password to activate your account.')
        user=User(email=item.email,company=db.get(Organization,item.organization_id).name,full_name=item.full_name,password_hash=hash_password(data.password),verified=True)
        db.add(user);db.flush()
    if db.scalar(select(Membership).where(Membership.organization_id==item.organization_id,Membership.user_id==user.id)): raise HTTPException(409,'This account is already a member.')
    db.add(Membership(organization_id=item.organization_id,user_id=user.id,role=item.role,department=item.department,active=True))
    item.used_at=now()
    organization_name = db.get(Organization, item.organization_id).name
    email, full_name, role = user.email, user.full_name, item.role
    db.commit()
    sent = send_employee_welcome(email, full_name, organization_name, role)
    message = 'Account activated. Sign in using the role in your invitation.'
    if not sent: message += ' The welcome email could not be sent.'
    return {'message': message, 'welcome_email_sent': sent}
