"""Read-only maintenance calendar backed by existing organization records."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from main import db_session
from machines import Machine
from organizations import Membership, context
from preventive import PreventiveSchedule
from work_orders import WorkOrder

router = APIRouter(prefix='/api/maintenance-calendar', tags=['maintenance calendar'])
MAX_PER_TYPE = 1000


@router.get('')
def calendar_events(start: date, end: date, member: Membership = Depends(context), db: Session = Depends(db_session)):
    if member.role not in ('admin', 'manager', 'viewer'):
        raise HTTPException(403, 'You do not have access to the maintenance calendar.')
    if end < start or (end - start).days > 92:
        raise HTTPException(422, 'Choose a valid date range of at most 93 days.')

    orders = db.execute(
        select(WorkOrder, Machine.name, Machine.asset_code, Machine.archived)
        .join(Machine, WorkOrder.machine_id == Machine.id)
        .where(WorkOrder.organization_id == member.organization_id,
               Machine.organization_id == member.organization_id,
               WorkOrder.due_date >= start, WorkOrder.due_date <= end)
        .order_by(WorkOrder.due_date, WorkOrder.id).limit(MAX_PER_TYPE + 1)
    ).all()
    schedules = db.execute(
        select(PreventiveSchedule, Machine.name, Machine.asset_code, Machine.archived)
        .join(Machine, PreventiveSchedule.machine_id == Machine.id)
        .where(PreventiveSchedule.organization_id == member.organization_id,
               Machine.organization_id == member.organization_id,
               PreventiveSchedule.active.is_(True),
               PreventiveSchedule.next_due >= start, PreventiveSchedule.next_due <= end)
        .order_by(PreventiveSchedule.next_due, PreventiveSchedule.id).limit(MAX_PER_TYPE + 1)
    ).all()
    events = [
        {'kind': 'work_order', 'id': order.id, 'date': order.due_date, 'title': order.title,
         'machine_name': name, 'asset_code': code, 'status': order.status,
         'number': order.number, 'machine_archived': archived}
        for order, name, code, archived in orders[:MAX_PER_TYPE]
    ] + [
        {'kind': 'schedule', 'id': schedule.id, 'date': schedule.next_due, 'title': schedule.title,
         'machine_name': name, 'asset_code': code, 'status': 'active',
         'number': None, 'machine_archived': archived}
        for schedule, name, code, archived in schedules[:MAX_PER_TYPE]
    ]
    events.sort(key=lambda event: (event['date'], event['kind'], event['id']))
    return {'events': events, 'truncated': len(orders) > MAX_PER_TYPE or len(schedules) > MAX_PER_TYPE}
