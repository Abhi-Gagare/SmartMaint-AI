"""Email-based, single-use password reset for verified accounts."""
import logging
import secrets
from datetime import datetime, timedelta
from html import escape

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import DateTime, ForeignKey, String, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, LoginAttempt, LoginSession, User, aware, db_session, digest, hash_password, now, send_email, settings

router = APIRouter(prefix='/api/auth/password-reset', tags=['authentication'])
logger = logging.getLogger(__name__)
GENERIC_MESSAGE = 'If an eligible account exists, a reset link will be sent to its email address.'


class PasswordReset(Base):
    __tablename__ = 'password_resets'
    email_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResetRequest(BaseModel):
    email: EmailStr


class ResetConfirm(BaseModel):
    token: str = Field(min_length=32, max_length=200)
    password: str = Field(min_length=8, max_length=128)

    @field_validator('password')
    @classmethod
    def strong_password(cls, value):
        if not (any(c.islower() for c in value) and any(c.isupper() for c in value)
                and any(c.isdigit() for c in value) and any(not c.isalnum() for c in value)):
            raise ValueError('Use uppercase and lowercase letters, a number, and a special character.')
        return value


@router.post('/request')
def request_reset(data: ResetRequest, db: Session = Depends(db_session)):
    email = str(data.email).lower()
    email_hash = digest('password-reset-email:' + email)
    current = now()
    # One row per address also applies the same cooldown to unknown accounts.
    created = db.scalar(insert(PasswordReset).values(email_hash=email_hash, requested_at=current)
                        .on_conflict_do_nothing(index_elements=['email_hash']).returning(PasswordReset.email_hash))
    item = db.scalar(select(PasswordReset).where(PasswordReset.email_hash == email_hash).with_for_update())
    if created is None and aware(item.requested_at) > current - timedelta(minutes=1):
        db.commit()
        return {'message': GENERIC_MESSAGE}
    user = db.scalar(select(User).where(User.email == email, User.verified.is_(True)))
    token = secrets.token_urlsafe(32) if user else None
    item.user_id = user.id if user else None
    item.token_hash = digest('password-reset:' + token) if token else None
    item.requested_at, item.expires_at, item.used_at = current, current + timedelta(minutes=30) if token else None, None
    name = user.full_name if user else None
    db.commit()
    if token:
        url = f'{settings.frontend_origin.rstrip("/")}/reset-password#{token}'
        plain = (f'Hello {name},\n\nWe received a request to reset your SmartMaint AI password. '
                 f'Use this one-time link within 30 minutes:\n\n{url}\n\n'
                 'If you did not request this, you can ignore this email.\n\nThe SmartMaint AI team')
        html = (f'<div style="font-family:Arial,sans-serif;color:#173149;max-width:560px;margin:auto">'
                f'<div style="background:#102d48;color:white;padding:24px;font-size:20px;font-weight:bold">SmartMaint AI</div>'
                f'<div style="padding:28px;border:1px solid #e2eaee"><h1>Reset your password</h1>'
                f'<p>Hello {escape(name)},</p><p>We received a request to reset your password. '
                f'This one-time link expires in 30 minutes.</p><p><a href="{escape(url, quote=True)}" '
                f'style="display:inline-block;background:#123650;color:white;padding:13px 20px;text-decoration:none">Reset password</a></p>'
                f'<p>If you did not request this, ignore this email.</p><p>The SmartMaint AI team</p></div></div>')
        try:
            send_email(email, 'Reset your SmartMaint AI password', plain, html)
        except Exception:
            logger.exception('Password reset email delivery failed')
    return {'message': GENERIC_MESSAGE}


@router.post('/confirm')
def confirm_reset(data: ResetConfirm, db: Session = Depends(db_session)):
    item = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == digest('password-reset:' + data.token)).with_for_update())
    if not item or not item.user_id or item.used_at or not item.expires_at or aware(item.expires_at) <= now():
        raise HTTPException(400, 'This reset link is invalid or expired. Please request a new one.')
    user = db.scalar(select(User).where(User.id == item.user_id, User.verified.is_(True)).with_for_update())
    if not user:
        raise HTTPException(400, 'This reset link is invalid or expired. Please request a new one.')
    user.password_hash = hash_password(data.password)
    item.used_at = now()
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.execute(delete(LoginAttempt).where(LoginAttempt.email_hash == digest('login:' + user.email)))
    db.commit()
    return {'message': 'Your password has been updated. Please sign in again.'}
