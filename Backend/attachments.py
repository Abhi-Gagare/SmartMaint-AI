"""Private work-order attachments, stored in PostgreSQL with bounded uploads."""
from datetime import datetime
from io import BytesIO
from urllib.parse import quote
import warnings

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from PIL import Image, UnidentifiedImageError
from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from main import Base, db_session, now
from organizations import Membership, context, resolve_membership
from work_orders import owned_order

router = APIRouter(prefix='/api/work-orders', tags=['work order attachments'])
MAX_BYTES = 5 * 1024 * 1024
MAX_FILES = 20
MAX_PIXELS = 20_000_000
ALLOWED = {'application/pdf', 'image/jpeg', 'image/png'}


class WorkOrderAttachment(Base):
    __tablename__ = 'work_order_attachments'
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey('organizations.id', ondelete='RESTRICT'), index=True)
    work_order_id: Mapped[int] = mapped_column(ForeignKey('work_orders.id', ondelete='RESTRICT'), index=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(50))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def get_attachment(identifier: int, order_id: int, member: Membership, db: Session, lock: bool = False):
    query = select(WorkOrderAttachment).where(WorkOrderAttachment.id == identifier,
            WorkOrderAttachment.work_order_id == order_id, WorkOrderAttachment.organization_id == member.organization_id,
            WorkOrderAttachment.removed_at.is_(None))
    item = db.scalar(query.with_for_update() if lock else query)
    if not item: raise HTTPException(404, 'Attachment not found.')
    return item


def validate_file(content: bytes, content_type: str):
    if not content or content_type not in ALLOWED: raise HTTPException(415, 'Upload a PDF, JPEG or PNG file.')
    if content_type == 'application/pdf':
        if not content.startswith(b'%PDF-'): raise HTTPException(415, 'The file does not match its type.')
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            image = Image.open(BytesIO(content))
            if image.width * image.height > MAX_PIXELS or image.format != ('JPEG' if content_type == 'image/jpeg' else 'PNG'):
                raise HTTPException(415, 'The image format or dimensions are not supported.')
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(415, 'The image is invalid or too large.')


@router.get('/{order_id}/attachments')
def list_attachments(order_id: int, member: Membership = Depends(context), db: Session = Depends(db_session)):
    owned_order(order_id, member, db)
    rows = db.execute(select(WorkOrderAttachment.id, WorkOrderAttachment.filename, WorkOrderAttachment.content_type,
                             func.octet_length(WorkOrderAttachment.data), WorkOrderAttachment.uploaded_by_id, WorkOrderAttachment.created_at)
                      .where(WorkOrderAttachment.organization_id == member.organization_id,
                             WorkOrderAttachment.work_order_id == order_id, WorkOrderAttachment.removed_at.is_(None))
                      .order_by(WorkOrderAttachment.id.desc())).all()
    return {'items':[{'id':r[0], 'filename':r[1], 'content_type':r[2], 'size':r[3], 'uploaded_by_id':r[4], 'created_at':r[5]} for r in rows]}


@router.post('/{order_id}/attachments', status_code=201)
async def upload_attachment(order_id: int, request: Request, filename: str = Query(min_length=1, max_length=255),
                            member: Membership = Depends(context), db: Session = Depends(db_session)):
    owned_order(order_id, member, db)
    if member.role not in ('admin','manager','technician'): raise HTTPException(403, 'You cannot upload attachments.')
    if any(ord(c) < 32 or ord(c) == 127 or c in '/\\' for c in filename) or not filename.strip():
        raise HTTPException(422, 'Invalid filename.')
    content_type = request.headers.get('content-type', '').split(';', 1)[0].strip().lower()
    if content_type not in ALLOWED: raise HTTPException(415, 'Upload a PDF, JPEG or PNG file.')
    extensions = {'application/pdf':('.pdf',), 'image/jpeg':('.jpg','.jpeg'), 'image/png':('.png',)}
    if not filename.lower().endswith(extensions[content_type]): raise HTTPException(415, 'The file extension does not match its type.')
    db.rollback()  # Do not hold a row lock or database connection while the client uploads.
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BYTES: raise HTTPException(413, 'The file must be 5 MB or smaller.')
        chunks.append(chunk)
    content = b''.join(chunks)
    validate_file(content, content_type)
    from machines import current_user
    member = resolve_membership(request, current_user(request, db), db)
    if member.role not in ('admin','manager','technician'): raise HTTPException(403, 'You cannot upload attachments.')
    order = owned_order(order_id, member, db, lock=True)
    count = db.scalar(select(func.count()).select_from(WorkOrderAttachment).where(WorkOrderAttachment.organization_id == member.organization_id,
                      WorkOrderAttachment.work_order_id == order.id, WorkOrderAttachment.removed_at.is_(None))) or 0
    if count >= MAX_FILES: raise HTTPException(409, 'This work order already has 20 attachments.')
    item = WorkOrderAttachment(organization_id=member.organization_id, work_order_id=order.id, uploaded_by_id=member.user_id,
                               filename=filename.strip(), content_type=content_type, data=content)
    db.add(item); db.commit(); db.refresh(item)
    return {'id':item.id, 'filename':item.filename, 'content_type':item.content_type, 'size':len(content),
            'uploaded_by_id':item.uploaded_by_id, 'created_at':item.created_at}


@router.get('/{order_id}/attachments/{identifier}')
def download_attachment(order_id: int, identifier: int, member: Membership = Depends(context), db: Session = Depends(db_session)):
    owned_order(order_id, member, db)
    item = get_attachment(identifier, order_id, member, db)
    return Response(content=item.data, media_type='application/octet-stream', headers={
        'Content-Disposition':f"attachment; filename*=UTF-8''{quote(item.filename, safe='')}",
        'X-Content-Type-Options':'nosniff', 'Cache-Control':'private, no-store'})


@router.delete('/{order_id}/attachments/{identifier}')
def remove_attachment(order_id: int, identifier: int, member: Membership = Depends(context), db: Session = Depends(db_session)):
    owned_order(order_id, member, db, lock=True)
    item = get_attachment(identifier, order_id, member, db, lock=True)
    if member.role not in ('admin','manager') and not (member.role == 'technician' and item.uploaded_by_id == member.user_id):
        raise HTTPException(403, 'You cannot remove this attachment.')
    item.removed_at = now(); item.removed_by_id = member.user_id; db.commit()
    return {'message':'Attachment removed.'}
