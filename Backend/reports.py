"""Read-only organization-scoped operational reports from existing records."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from breakdowns import Breakdown
from machines import Machine
from main import db_session, now
from organizations import Membership, context
from work_orders import WorkOrder

router = APIRouter(prefix='/api/reports', tags=['reports'])
STATUSES = ('open', 'assigned', 'in_progress', 'on_hold', 'completed', 'cancelled')
PRIORITIES = ('low', 'medium', 'high', 'critical')
MAX_MACHINES = 10


@router.get('/maintenance')
def maintenance_report(start: date, end: date, member: Membership = Depends(context), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager', 'viewer'):
        raise HTTPException(403, 'You do not have access to reports.')
    if end < start or (end - start).days > 365 or end == date.max:
        raise HTTPException(422, 'Choose a valid date range of at most 366 days.')
    begin = datetime.combine(start, time.min, tzinfo=timezone.utc)
    finish = datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc)
    today = now().date()
    order_filters = [WorkOrder.organization_id == member.organization_id,
                     WorkOrder.created_at >= begin, WorkOrder.created_at < finish]
    breakdown_filters = [Breakdown.organization_id == member.organization_id,
                         Breakdown.started_at >= begin, Breakdown.started_at < finish]
    order_stats = db.execute(select(
        func.count(WorkOrder.id),
        func.count(WorkOrder.id).filter(WorkOrder.status.not_in(('completed', 'cancelled')), WorkOrder.due_date < today),
        func.coalesce(func.sum(WorkOrder.labor_hours), 0),
        func.coalesce(func.sum(WorkOrder.repair_cost), 0),
    ).where(*order_filters)).one()
    status_counts = dict(db.execute(select(WorkOrder.status, func.count(WorkOrder.id)).where(*order_filters).group_by(WorkOrder.status)).all())
    priority_counts = dict(db.execute(select(WorkOrder.priority, func.count(WorkOrder.id)).where(*order_filters).group_by(WorkOrder.priority)).all())
    minutes = func.extract('epoch', Breakdown.ended_at - Breakdown.started_at) / 60
    breakdown_stats = db.execute(select(
        func.count(Breakdown.id),
        func.count(Breakdown.id).filter(Breakdown.ended_at.is_(None)),
        func.count(Breakdown.id).filter(Breakdown.ended_at.is_not(None)),
        func.coalesce(func.sum(minutes), 0),
    ).where(*breakdown_filters)).one()
    work_by_machine = db.execute(
        select(Machine.id, Machine.name, Machine.asset_code, Machine.archived, func.count(WorkOrder.id).label('count'))
        .join(WorkOrder, WorkOrder.machine_id == Machine.id)
        .where(Machine.organization_id == member.organization_id, *order_filters)
        .group_by(Machine.id, Machine.name, Machine.asset_code, Machine.archived)
        .order_by(func.count(WorkOrder.id).desc(), Machine.id).limit(MAX_MACHINES + 1)
    ).all()
    breakdown_by_machine = db.execute(
        select(Machine.id, Machine.name, Machine.asset_code, Machine.archived,
               func.count(Breakdown.id).label('count'), func.coalesce(func.sum(minutes), 0).label('minutes'))
        .join(Breakdown, Breakdown.machine_id == Machine.id)
        .where(Machine.organization_id == member.organization_id, *breakdown_filters)
        .group_by(Machine.id, Machine.name, Machine.asset_code, Machine.archived)
        .order_by(func.count(Breakdown.id).desc(), Machine.id).limit(MAX_MACHINES + 1)
    ).all()
    return {
        'start': start, 'end': end, 'as_of': today,
        'work_orders': {'total': order_stats[0], 'overdue': order_stats[1],
                        'labor_hours': str(order_stats[2]), 'repair_cost': str(order_stats[3]),
                        'statuses': {key: status_counts.get(key, 0) for key in STATUSES},
                        'priorities': {key: priority_counts.get(key, 0) for key in PRIORITIES}},
        'breakdowns': {'total': breakdown_stats[0], 'open': breakdown_stats[1], 'resolved': breakdown_stats[2],
                       'closed_downtime_minutes': str(round(Decimal(breakdown_stats[3]), 2))},
        'work_by_machine': [{'id': row.id, 'name': row.name, 'asset_code': row.asset_code,
                             'archived': row.archived, 'count': row._mapping['count']} for row in work_by_machine[:MAX_MACHINES]],
        'work_by_machine_truncated': len(work_by_machine) > MAX_MACHINES,
        'breakdowns_by_machine': [{'id': row.id, 'name': row.name, 'asset_code': row.asset_code,
                                   'archived': row.archived, 'count': row._mapping['count'],
                                   'closed_downtime_minutes': str(round(Decimal(row._mapping['minutes']), 2))}
                                  for row in breakdown_by_machine[:MAX_MACHINES]],
        'breakdowns_by_machine_truncated': len(breakdown_by_machine) > MAX_MACHINES,
    }
