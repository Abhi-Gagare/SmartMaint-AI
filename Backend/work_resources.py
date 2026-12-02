"""Read-only checklist and job-note indexes, scoped like work orders."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from attachments import WorkOrderAttachment
from machines import Machine
from main import db_session
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/work-resources', tags=['work resources'])


@router.get('/{resource}')
def list_resources(resource: Literal['checklists','notes'], page: int = Query(1, ge=1, le=100000),
                   page_size: int = Query(10, ge=1, le=100), member: Membership = Depends(context), db: Session = Depends(db_session)):
    if member.role not in ('admin','technician'): raise HTTPException(403, 'You do not have access to this work resource.')
    attachment_count = (select(func.count(WorkOrderAttachment.id)).where(
        WorkOrderAttachment.organization_id == member.organization_id,
        WorkOrderAttachment.work_order_id == WorkOrder.id,
        WorkOrderAttachment.removed_at.is_(None)).correlate(WorkOrder).scalar_subquery())
    filters = [WorkOrder.organization_id == member.organization_id, Machine.organization_id == member.organization_id]
    if member.role == 'technician': filters.append(WorkOrder.assigned_user_id == member.user_id)
    if resource == 'checklists': filters.append(func.json_array_length(WorkOrder.checklist) > 0)
    else: filters.append(or_(WorkOrder.technician_notes.is_not(None), attachment_count > 0))
    query = select(WorkOrder, Machine.name, Machine.asset_code, attachment_count.label('attachment_count')).join(
        Machine, WorkOrder.machine_id == Machine.id).where(*filters)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(WorkOrder.updated_at.desc(), WorkOrder.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return {'items':[{'id':order.id,'number':order.number,'title':order.title,'status':order.status,
                      'machine_name':name,'asset_code':code,'checklist':order.checklist if resource == 'checklists' else [],
                      'notes':order.technician_notes if resource == 'notes' else None,
                      'attachment_count':count if resource == 'notes' else 0} for order,name,code,count in rows],
            'total':total,'page':page,'page_size':page_size}
