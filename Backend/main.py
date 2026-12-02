import hashlib
import hmac
import logging
import secrets
import smtplib
from pathlib import Path
from typing import Literal
from email_templates import welcome_email
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, EmailStr, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, create_engine, delete, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parent / '.env', extra='ignore')
    database_url: str
    secret_key: str = Field(min_length=32)
    smtp_host: str = 'smtp.gmail.com'
    smtp_port: int = 587
    smtp_username: str
    smtp_password: str
    mail_from: str
    frontend_origin: str = 'http://localhost:5173'
    cookie_secure: bool = True

settings = Settings()
engine = create_engine(settings.database_url, pool_pre_ping=True, pool_timeout=5, connect_args={'connect_timeout': 5})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
app = FastAPI(title='SmartMaint AI Authentication')
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin], allow_credentials=True, allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])
logger = logging.getLogger(__name__)

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # Pydantic validation details can include submitted passwords and tokens.
    errors = [{'loc': error.get('loc'), 'msg': error.get('msg'), 'type': error.get('type')} for error in exc.errors()]
    return JSONResponse(status_code=422, content={'detail': errors})

@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.exception('Database operation failed', exc_info=exc)
    return JSONResponse(status_code=503, content={'detail': 'The database is unavailable. Check the backend configuration and server logs.'})

@app.middleware('http')
async def check_origin(request: Request, call_next):
    origin = request.headers.get('origin')
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and origin and origin != settings.frontend_origin:
        return JSONResponse(status_code=403, content={'detail': 'Origin not allowed.'})
    return await call_next(request)


class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    company: Mapped[str] = mapped_column(String(150))
    full_name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(String(255))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    code_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    code_sent: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
class LoginAttempt(Base):
    __tablename__ = 'login_attempts'
    email_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class LoginSession(Base):
    __tablename__ = 'login_sessions'
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE', name='fk_login_sessions_user_id'), index=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    selected_role: Mapped[str | None] = mapped_column(String(20))

def db_session():
    with SessionLocal() as db:
        yield db

@app.get('/api/health')
def health(db: Session = Depends(db_session)):
    db.execute(text('SELECT 1'))
    return {'status': 'ok', 'database': 'connected'}

def now(): return datetime.now(timezone.utc)
def aware(value): return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value
def digest(value: str): return hmac.new(settings.secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()
def hash_password(password: str):
    salt = secrets.token_hex(16)
    hashed = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f'{salt}${hashed}'
def check_password(password, stored):
    salt, expected = stored.split('$', 1)
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex(), expected)
def send_email(to, subject, body, html=None):
    message = EmailMessage()
    message['Subject'] = subject
    message['From'] = formataddr(('SmartMaint AI', parseaddr(settings.mail_from)[1]))
    message['To'] = to
    message.set_content(body)
    if html is not None:
        message.add_alternative(html, subtype='html')
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)

def issue_session(db, user, response, remember=False, role="admin", organization_id=None):
    token = secrets.token_urlsafe(32)
    duration = timedelta(days=30 if remember else 1)
    db.add(LoginSession(token_hash=digest(token), user_id=user.id, expires=now()+duration, selected_role=role))
    db.commit()
    response.delete_cookie('smartmaint_org', path='/', secure=settings.cookie_secure, httponly=True, samesite='lax')
    if organization_id is not None:
        response.set_cookie('smartmaint_org', str(organization_id), httponly=True, secure=settings.cookie_secure, samesite='lax', path='/')
    response.set_cookie('smartmaint_session', token, httponly=True, secure=settings.cookie_secure, samesite='lax', max_age=int(duration.total_seconds()) if remember else None, path='/')

class Registration(BaseModel):
    model_config = {'extra': 'forbid'}
    email: EmailStr
    company: str = Field(min_length=1, max_length=150)
    full_name: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    terms: bool
    @field_validator('company', 'full_name')
    @classmethod
    def valid_name(cls, value):
        if not value.strip(): raise ValueError('This field is required')
        return value.strip()
    @field_validator('password')
    @classmethod
    def strong_password(cls, value):
        if not (any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value) and any(not c.isalnum() for c in value)):
            raise ValueError('Password must include uppercase, lowercase, a number, and a special character')
        return value
class Verification(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r'^\d{6}$')
class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)
    remember: bool = False
    role: Literal['admin', 'manager', 'technician', 'viewer']

@app.post('/api/auth/register')
def register(data: Registration, db: Session = Depends(db_session)):
    if not data.terms: raise HTTPException(422, 'Accept the terms to continue.')
    email = str(data.email).lower()
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if user and user.verified: raise HTTPException(400, 'Unable to start registration with this email. Please sign in or use another email.')
    if user and user.code_sent and aware(user.code_sent) > now() - timedelta(seconds=60):
        raise HTTPException(429, 'Please wait one minute before requesting another code.')
    if not user:
        from organizations import Organization, Membership
        user = User(email=email, company=data.company, full_name=data.full_name, password_hash=hash_password(data.password), verified=False)
        db.add(user)
        db.flush()
        org = Organization(name=data.company)
        db.add(org)
        db.flush()
        db.add(Membership(organization_id=org.id, user_id=user.id, role='admin'))
    # A resend never replaces a pending account's password or organization.
    code = f'{secrets.randbelow(1000000):06d}'
    user.code_hash = digest(email + ':' + code)
    user.code_expires, user.code_sent, user.attempts = now()+timedelta(minutes=10), now(), 0
    try:
        db.flush()
        send_email(email, 'Your SmartMaint AI verification code', f'Hello {user.full_name},\n\nYour verification code is: {code}\n\nThis code expires in 10 minutes. If you did not request an account, you can ignore this email.\n\nThe SmartMaint AI team')
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception('Could not send verification email')
        raise HTTPException(503, 'Could not send the verification email. Please try again later.')
    return {'message': 'Verification code sent.', 'expires_in': 600}

@app.post('/api/auth/verify')
def verify(data: Verification, response: Response, db: Session = Depends(db_session)):
    email = str(data.email).lower()
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if not user or user.verified or not user.code_hash or not user.code_expires or aware(user.code_expires) <= now() or user.attempts >= 5:
        raise HTTPException(400, 'Code is invalid or expired. Please register again to request a new code.')
    if not hmac.compare_digest(user.code_hash, digest(email + ':' + data.code)):
        user.attempts += 1
        db.commit()
        raise HTTPException(400, 'Incorrect code. Check the code and try again.')
    user.verified, user.code_hash, user.code_expires = True, None, None
    issue_session(db, user, response)
    try:
        text, html = welcome_email(user.full_name, settings.frontend_origin)
        send_email(email, 'Welcome to SmartMaint AI', text, html)
    except Exception:
        logger.exception('Could not send welcome email')
        return {'message': 'Your account is verified. The welcome email could not be sent.'}
    return {'message': 'Your account is verified. A welcome email has been sent.'}

@app.post('/api/auth/login')
def login(data: Login, response: Response, db: Session = Depends(db_session)):
    from sqlalchemy.dialects.postgresql import insert
    email = str(data.email).lower()
    key = digest('login:' + email)
    db.execute(insert(LoginAttempt).values(email_hash=key, failures=0, window_start=now()).on_conflict_do_nothing(index_elements=['email_hash']))
    attempt = db.scalar(select(LoginAttempt).where(LoginAttempt.email_hash == key).with_for_update())
    if aware(attempt.window_start) <= now() - timedelta(minutes=15):
        attempt.failures, attempt.window_start = 0, now()
    if attempt.failures >= 5:
        db.commit()
        raise HTTPException(429, 'Too many attempts. Please try again after 15 minutes.')
    user = db.scalar(select(User).where(User.email == email))
    # Always perform a password hash, including for unknown accounts.
    stored = user.password_hash if user else '00000000000000000000000000000000$' + '0' * 128
    valid = check_password(data.password, stored)
    if not user or not valid or not user.verified:
        attempt.failures += 1
        db.commit()
        raise HTTPException(401, 'Invalid email or password, or email is not verified.')
    from organizations import Membership
    membership = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.role == data.role, Membership.active.is_(True)).order_by(Membership.id))
    if not membership:
        attempt.failures += 1
        db.commit()
        raise HTTPException(401, 'Invalid credentials or unavailable role.')
    db.delete(attempt)
    issue_session(db, user, response, data.remember, role=data.role, organization_id=membership.organization_id)
    return {'message': 'Signed in successfully.'}

@app.get('/api/auth/session')
def session(request: Request, db: Session = Depends(db_session)):
    token = request.cookies.get('smartmaint_session')
    active = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest(token))) if token else None
    if not active or not active.selected_role or aware(active.expires) <= now(): raise HTTPException(401, 'Not signed in.')
    user = db.get(User, active.user_id)
    if not user or not user.verified: raise HTTPException(401, 'Not signed in.')
    from organizations import resolve_membership
    membership = resolve_membership(request, user, db)
    return {'email': user.email, 'full_name': user.full_name, 'company': user.company, 'role': membership.role}

@app.post('/api/auth/logout')
def logout(request: Request, response: Response, db: Session = Depends(db_session)):
    token = request.cookies.get('smartmaint_session')
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(token)))
        db.commit()
    response.delete_cookie('smartmaint_session', path='/', secure=settings.cookie_secure, httponly=True, samesite='lax')
    response.delete_cookie('smartmaint_org', path='/', secure=settings.cookie_secure, httponly=True, samesite='lax')
    return {'message': 'Signed out.'}


from machines import router as machines_router
app.include_router(machines_router)

from work_orders import router as work_orders_router
app.include_router(work_orders_router)

from organizations import router as organizations_router
app.include_router(organizations_router)

from employee_activation import router as employee_activation_router
app.include_router(employee_activation_router)

from access import router as access_router
app.include_router(access_router)

from password_reset import router as password_reset_router
app.include_router(password_reset_router)

from preventive import router as preventive_router
app.include_router(preventive_router)

from maintenance_calendar import router as maintenance_calendar_router
app.include_router(maintenance_calendar_router)

from reminders import router as reminders_router
app.include_router(reminders_router)

from breakdowns import router as breakdowns_router
app.include_router(breakdowns_router)

from reports import router as reports_router
app.include_router(reports_router)

from inventory import router as inventory_router
app.include_router(inventory_router)

from parts_requests import router as parts_requests_router
app.include_router(parts_requests_router)

from fault_reports import router as fault_reports_router
app.include_router(fault_reports_router)

from team_workload import router as team_workload_router
app.include_router(team_workload_router)

from attachments import router as attachments_router
app.include_router(attachments_router)

from work_resources import router as work_resources_router
app.include_router(work_resources_router)

from factories import router as factories_router
app.include_router(factories_router)
