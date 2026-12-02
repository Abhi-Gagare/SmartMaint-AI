"""Live work-order reminders, scoped to the current organization and role."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from main import db_session, now
from machines import Machine
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/reminders', tags=['work reminders'])


@router.get('')
def list_reminders(page: int = Query(1, ge=1, le=100000), page_size: int = Query(10, ge=1, le=100),
                   member: Membership = Depends(context), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager', 'technician'):
        raise HTTPException(403, 'You do not have access to work reminders.')
    today = now().date()
    filters = [WorkOrder.organization_id == member.organization_id,
               Machine.organization_id == member.organization_id,
               WorkOrder.status.not_in(('completed', 'cancelled'))]
    if member.role == 'technician':
        filters.append(WorkOrder.assigned_user_id == member.user_id)
    else:
        filters.append(WorkOrder.due_date <= today)
    query = select(WorkOrder, Machine.name, Machine.asset_code).join(Machine, WorkOrder.machine_id == Machine.id).where(*filters)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(WorkOrder.due_date.asc().nulls_last(), WorkOrder.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for order, name, code in rows:
        kind = ('overdue' if order.due_date and order.due_date < today else
                'due_today' if order.due_date == today else 'assigned')
        items.append({'work_order_id': order.id, 'number': order.number, 'title': order.title,
                      'machine_name': name, 'asset_code': code, 'due_date': order.due_date,
                      'status': order.status, 'priority': order.priority, 'kind': kind})
    return {'items': items, 'total': total, 'page': page, 'page_size': page_size, 'as_of': today}
