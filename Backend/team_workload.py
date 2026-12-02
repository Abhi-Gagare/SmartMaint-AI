"""Current technician workload from existing memberships and work orders."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from main import User, db_session, now
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/team-workload', tags=['team workload'])


@router.get('')
def workload(page: int = Query(1, ge=1, le=100000), page_size: int = Query(20, ge=1, le=100),
             member: Membership = Depends(context), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager'):
        raise HTTPException(403, 'Manager or admin access required.')
    today = now().date()
    filters = [Membership.organization_id == member.organization_id, Membership.role == 'technician', Membership.active.is_(True)]
    total = db.scalar(select(func.count()).select_from(Membership).where(*filters)) or 0
    rows = db.execute(
        select(User.id, User.full_name, Membership.department,
               func.count(WorkOrder.id).label('active_count'),
               func.count(WorkOrder.id).filter(WorkOrder.due_date < today).label('overdue_count'))
        .join(Membership, Membership.user_id == User.id)
        .outerjoin(WorkOrder, and_(WorkOrder.organization_id == member.organization_id,
                                   WorkOrder.assigned_user_id == User.id,
                                   WorkOrder.status.not_in(('completed','cancelled'))))
        .where(*filters).group_by(User.id, User.full_name, Membership.department)
        .order_by(User.full_name, User.id).offset((page-1)*page_size).limit(page_size)
    ).all()
    return {'items':[{'user_id':r.id, 'name':r.full_name, 'department':r.department,
                      'active_orders':r.active_count, 'overdue_orders':r.overdue_count} for r in rows],
            'total':total, 'page':page, 'page_size':page_size, 'as_of':today}
