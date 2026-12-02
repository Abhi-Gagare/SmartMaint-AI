"""Organizations, membership, and verified-user invitations."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from main import Base, User, db_session
from machines import current_user
from invitation_mail import send_employee_welcome

router = APIRouter(prefix='/api/organizations', tags=['organizations'])
ROLES = ('admin', 'manager', 'technician', 'viewer')
class Organization(Base):
    __tablename__ = 'organizations'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
class Membership(Base):
    __tablename__ = 'organization_memberships'
    __table_args__ = (UniqueConstraint('organization_id','user_id',name='uq_membership_org_user'), CheckConstraint("role IN ('admin','manager','technician','viewer')", name='ck_membership_role'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    department: Mapped[str | None] = mapped_column(String(150))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
class Invitation(Base):
    __tablename__ = 'organization_invitations'
    __table_args__ = (UniqueConstraint('organization_id','user_id',name='uq_org_invitation_user'), CheckConstraint("role IN ('admin','manager','technician','viewer')", name='ck_invitation_role'))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    invited_by: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)

class InviteInput(BaseModel):
    email: EmailStr
    role: str
class ChangeRole(BaseModel):
    role: str
    department: str | None = Field(default=None, max_length=150)

def resolve_membership(request: Request, user: User, db: Session) -> Membership:
    from main import LoginSession, digest, aware, now
    token = request.cookies.get('smartmaint_session')
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest(token))) if token else None
    if not session or session.user_id != user.id or not session.selected_role or aware(session.expires) <= now(): raise HTTPException(401, 'Please sign in again.')
    cookie = request.cookies.get('smartmaint_org')
    query = select(Membership).where(Membership.user_id == user.id, Membership.role == session.selected_role, Membership.active.is_(True))
    if cookie:
        if not cookie.isdigit(): raise HTTPException(403, 'Invalid organization.')
        query = query.where(Membership.organization_id == int(cookie))
    member = db.scalar(query.order_by(Membership.id))
    if not member and not cookie: member = db.scalar(query.order_by(Membership.id))
    if not member: raise HTTPException(403, 'Organization membership required.')
    return member

def context(request: Request, user: User = Depends(current_user), db: Session = Depends(db_session)) -> Membership:
    return resolve_membership(request, user, db)

def manager(member: Membership = Depends(context)) -> Membership:
    if member.role not in ('admin','manager'): raise HTTPException(403, 'Manager or admin access required.')
    return member

def admin(member: Membership = Depends(context)) -> Membership:
    if member.role != 'admin': raise HTTPException(403, 'Admin access required.')
    return member

@router.get('')
def list_organizations(request: Request, user: User = Depends(current_user), db: Session = Depends(db_session)):
    from main import LoginSession, digest
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest(request.cookies.get('smartmaint_session'))))
    rows = db.execute(select(Membership, Organization).join(Organization, Membership.organization_id == Organization.id).where(Membership.user_id == user.id, Membership.active.is_(True), Membership.role == session.selected_role).order_by(Membership.id)).all()
    return [{'id':org.id,'name':org.name,'role':member.role} for member,org in rows]

@router.post('/{org_id}/select')
def select_organization(org_id: int, response: Response, request: Request, user: User = Depends(current_user), db: Session = Depends(db_session)):
    from main import LoginSession, digest
    token = request.cookies.get('smartmaint_session')
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest(token))) if token else None
    if not session or not session.selected_role or not db.scalar(select(Membership).where(Membership.organization_id == org_id, Membership.user_id == user.id, Membership.role == session.selected_role, Membership.active.is_(True))): raise HTTPException(404, 'Organization not found for your current role.')
    from main import settings
    response.set_cookie('smartmaint_org', str(org_id), httponly=True, secure=settings.cookie_secure, samesite='lax', path='/')
    return {'message':'Organization selected.'}

@router.get('/members')
def members(member: Membership = Depends(admin), db: Session = Depends(db_session)):
    rows = db.execute(select(Membership,User).join(User, Membership.user_id == User.id).where(Membership.organization_id == member.organization_id)).all()
    return [{'id':m.user_id,'name':u.full_name,'email':u.email,'role':m.role,'department':m.department,'active':m.active} for m,u in rows]

@router.get('/invitations')
def invitations(user: User = Depends(current_user), db: Session = Depends(db_session)):
    rows = db.execute(select(Invitation,Organization).join(Organization, Invitation.organization_id == Organization.id).where(Invitation.user_id == user.id)).all()
    return [{'id':inv.id,'organization':org.name,'role':inv.role} for inv,org in rows]

@router.post('/invitations')
def invite(data: InviteInput, member: Membership = Depends(admin), db: Session = Depends(db_session)):
    if data.role not in ('manager','technician','viewer'): raise HTTPException(422, 'Invalid role.')
    user = db.scalar(select(User).where(User.email == str(data.email).lower(), User.verified.is_(True)))
    if not user: raise HTTPException(404, 'Verified account not found.')
    if user.id == member.user_id: raise HTTPException(400, 'You cannot invite yourself.')
    if db.scalar(select(Membership).where(Membership.organization_id == member.organization_id, Membership.user_id == user.id)): raise HTTPException(409, 'User is already a member.')
    if db.scalar(select(Invitation).where(Invitation.organization_id == member.organization_id, Invitation.user_id == user.id)): raise HTTPException(409, 'Invitation already exists.')
    db.add(Invitation(organization_id=member.organization_id, user_id=user.id, invited_by=member.user_id, role=data.role)); db.commit()
    return {'message':'Invitation created. The user must accept it while signed in.'}

@router.post('/invitations/{invite_id}/accept')
def accept(invite_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    inv = db.scalar(select(Invitation).where(Invitation.id == invite_id, Invitation.user_id == user.id).with_for_update())
    if not inv: raise HTTPException(404, 'Invitation not found.')
    if inv.role == 'admin': raise HTTPException(403, 'Legacy administrator invitations are no longer accepted.')
    inviter = db.scalar(select(Membership).where(Membership.organization_id == inv.organization_id, Membership.user_id == inv.invited_by, Membership.role == 'admin', Membership.active.is_(True)))
    if not inviter: raise HTTPException(403, 'This invitation is no longer valid.')
    if not db.scalar(select(Membership).where(Membership.organization_id == inv.organization_id, Membership.user_id == user.id)):
        db.add(Membership(organization_id=inv.organization_id, user_id=user.id, role=inv.role))
    db.delete(inv); db.commit(); return {'message':'Invitation accepted.'}

@router.put('/members/{user_id}')
def change_role(user_id: int, data: ChangeRole, actor: Membership = Depends(admin), db: Session = Depends(db_session)):
    if user_id == actor.user_id: raise HTTPException(403, 'You cannot change your own role.')
    db.scalar(select(Organization).where(Organization.id == actor.organization_id).with_for_update())
    db.refresh(actor)
    if not actor.active or actor.role != 'admin': raise HTTPException(403, 'Admin access required.')
    if data.role not in ROLES: raise HTTPException(422, 'Invalid role.')
    target = db.scalar(select(Membership).where(Membership.organization_id == actor.organization_id, Membership.user_id == user_id).with_for_update())
    if not target: raise HTTPException(404, 'Member not found.')
    if target.role == 'admin' and target.active and data.role != 'admin' and len(db.scalars(select(Membership.id).where(Membership.organization_id == actor.organization_id, Membership.role == 'admin', Membership.active.is_(True))).all()) <= 1: raise HTTPException(409, 'The last active admin must be retained.')
    target.role = data.role
    if 'department' in data.model_fields_set:
        target.department = (data.department or '').strip() or None
    db.commit(); return {'message':'Member updated.'}

@router.delete('/members/{user_id}')
def remove_member(user_id: int, actor: Membership = Depends(admin), db: Session = Depends(db_session)):
    if user_id == actor.user_id: raise HTTPException(403, 'You cannot remove yourself.')
    db.scalar(select(Organization).where(Organization.id == actor.organization_id).with_for_update())
    db.refresh(actor)
    if not actor.active or actor.role != 'admin': raise HTTPException(403, 'Admin access required.')
    target = db.scalar(select(Membership).where(Membership.organization_id == actor.organization_id, Membership.user_id == user_id).with_for_update())
    if not target: raise HTTPException(404, 'Member not found.')
    # Assigned work orders remain historical records; new assignments require current membership.
    if target.role == 'admin' and target.active and len(db.scalars(select(Membership.id).where(Membership.organization_id == actor.organization_id, Membership.role == 'admin', Membership.active.is_(True))).all()) <= 1: raise HTTPException(409, 'The last active admin must be retained.')
    target.active = False; db.commit(); return {'message':'Member deactivated.'}

@router.delete('/invitations/{invite_id}')
def decline(invite_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    inv = db.scalar(select(Invitation).where(Invitation.id == invite_id, Invitation.user_id == user.id).with_for_update())
    if not inv: raise HTTPException(404, 'Invitation not found.')
    db.delete(inv); db.commit(); return {'message':'Invitation declined.'}

@router.get('/current')
def current_organization(member: Membership = Depends(context), db: Session = Depends(db_session)):
    org = db.get(Organization, member.organization_id)
    return {'id':org.id,'name':org.name,'role':member.role,'user_id':member.user_id}

class OrganizationSettingsInput(BaseModel):
    model_config = {'extra':'forbid'}
    name: str = Field(min_length=1, max_length=150)

    @field_validator('name', mode='before')
    @classmethod
    def clean_name(cls, value):
        return value.strip() if isinstance(value, str) else value

@router.put('/current')
def update_current_organization(data: OrganizationSettingsInput, member: Membership = Depends(admin), db: Session = Depends(db_session)):
    org = db.scalar(select(Organization).where(Organization.id == member.organization_id).with_for_update())
    db.refresh(member)
    if not member.active or member.role != 'admin': raise HTTPException(403, 'Admin access required.')
    org.name = data.name
    db.commit()
    return {'id':org.id,'name':org.name,'role':member.role,'user_id':member.user_id}

@router.get('/pending')
def pending_invitations(member: Membership = Depends(admin), db: Session = Depends(db_session)):
    rows = db.execute(select(Invitation,User).join(User, Invitation.user_id == User.id).where(Invitation.organization_id == member.organization_id)).all()
    return [{'id':inv.id,'email':user.email,'role':inv.role} for inv,user in rows]

@router.delete('/pending/{invite_id}')
def revoke_invitation(invite_id: int, member: Membership = Depends(admin), db: Session = Depends(db_session)):
    invite = db.scalar(select(Invitation).where(Invitation.id == invite_id, Invitation.organization_id == member.organization_id).with_for_update())
    if not invite: raise HTTPException(404, 'Invitation not found.')
    db.delete(invite); db.commit(); return {'message':'Invitation revoked.'}


class MemberStatus(BaseModel):
    active: bool
    department: str | None = None

@router.put('/members/{user_id}/status')
def update_status(user_id: int, data: MemberStatus, actor: Membership = Depends(admin), db: Session = Depends(db_session)):
    if user_id == actor.user_id: raise HTTPException(403, 'You cannot deactivate yourself.')
    db.scalar(select(Organization).where(Organization.id == actor.organization_id).with_for_update())
    db.refresh(actor)
    if not actor.active or actor.role != 'admin': raise HTTPException(403, 'Admin access required.')
    target = db.scalar(select(Membership).where(Membership.organization_id == actor.organization_id, Membership.user_id == user_id).with_for_update())
    if not target: raise HTTPException(404, 'Member not found.')
    if not data.active and target.active and target.role == 'admin' and len(db.scalars(select(Membership.id).where(Membership.organization_id == actor.organization_id, Membership.role == 'admin', Membership.active.is_(True))).all()) <= 1: raise HTTPException(409, 'The last active admin must be retained.')
    if data.department is not None and len(data.department.strip()) > 150: raise HTTPException(422, 'Department is too long.')
    target.active = data.active
    if data.department is not None: target.department = data.department.strip() or None
    db.commit()
    return {'message':'Member updated.'}

@router.get('/technicians')
def technicians(member: Membership = Depends(context), db: Session = Depends(db_session)):
    query=select(Membership,User).join(User, Membership.user_id==User.id).where(Membership.organization_id==member.organization_id,Membership.role=='technician',Membership.active.is_(True))
    if member.role == 'technician': query=query.where(Membership.user_id==member.user_id)
    if member.role == 'viewer': return []
    return [{'id':m.user_id,'name':u.full_name,'email':u.email,'role':m.role} for m,u in db.execute(query).all()]
