"""Server-authoritative dashboard navigation policy."""
import re
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from main import db_session
from organizations import Membership, context

router = APIRouter(prefix='/api/access', tags=['access'])
ALL = ('admin', 'manager', 'technician', 'viewer')
OPERATIONS = ('admin', 'manager')
MANAGE = ('admin',)
TECHNICAL = ('admin', 'technician')
MODULES = (
    ('overview', '/dashboard', ALL),
    ('monitoring', '/dashboard/monitoring', MANAGE),
    ('diagnosis', '/dashboard/diagnosis', MANAGE),
    ('machines', '/dashboard/machines', ALL),
    ('alerts', '/dashboard/alerts', MANAGE),
    ('work_orders', '/dashboard/maintenance', ALL),
    ('preventive', '/dashboard/preventive', OPERATIONS),
    ('calendar', '/dashboard/calendar', ('admin', 'manager', 'viewer')),
    ('team_performance', '/dashboard/team-performance', OPERATIONS),
    ('breakdowns', '/dashboard/breakdowns', ('admin', 'manager', 'viewer')),
    ('inventory', '/dashboard/inventory', OPERATIONS),
    ('reports', '/dashboard/reports', ('admin', 'manager', 'viewer')),
    ('checklists', '/dashboard/checklists', TECHNICAL),
    ('fault_reports', '/dashboard/fault-reports', ('admin', 'manager', 'technician')),
    ('parts_requests', '/dashboard/parts-requests', ('admin', 'manager', 'technician')),
    ('task_history', '/dashboard/task-history', ('technician',)),
    ('today', '/dashboard/today', ('technician',)),
    ('job_notes', '/dashboard/job-notes', TECHNICAL),
    ('notifications', '/dashboard/notifications', ('admin', 'manager', 'technician')),
    ('users', '/dashboard/users', MANAGE),
    ('settings', '/dashboard/settings', MANAGE),
    ('factories', '/dashboard/factories', MANAGE),
    ('audit_logs', '/dashboard/audit-logs', MANAGE),
    ('team', '/dashboard/team', ALL),
)

def route_module(path: str):
    path = path.rstrip('/') or '/'
    for key, base, roles in MODULES:
        if path == base or (key in ('machines', 'work_orders') and path.startswith(base + '/')):
            return key, base, roles
    return None

@router.get('/navigation')
def navigation(member: Membership = Depends(context)):
    return {'role': member.role, 'allowed': [key for key, _, roles in MODULES if member.role in roles]}

@router.get('/route')
def authorize_route(path: str = Query(max_length=300), member: Membership = Depends(context), db: Session = Depends(db_session)):
    module = route_module(path)
    if module is None: raise HTTPException(404, 'Dashboard route not found.')
    if member.role not in module[2]: raise HTTPException(403, 'You do not have access to this page.')
    normalized = path.rstrip('/')
    if module[0] == 'machines' and (normalized.endswith('/new') or re.fullmatch(r'/dashboard/machines/\d+/edit', normalized)):
        if member.role not in OPERATIONS: raise HTTPException(403, 'You do not have permission to modify machines.')
    if module[0] == 'work_orders':
        if normalized.endswith('/new') and member.role not in OPERATIONS: raise HTTPException(403, 'You do not have permission to create work orders.')
        edit = re.fullmatch(r'/dashboard/maintenance/(\d+)/edit', normalized)
        if edit and member.role == 'viewer': raise HTTPException(403, 'You do not have permission to edit work orders.')
        if edit and member.role == 'technician':
            from work_orders import owned_order
            owned_order(int(edit.group(1)), member, db)
    return {'module': module[0]}
