"""Navigation and permission matrix tested against authenticated memberships."""
import pytest
from sqlalchemy import select
from main import app, db_session, LoginSession, User, digest
from organizations import Membership
from test_machines import client_and_users, machine, auth


def switch_role(token, role):
    generator=app.dependency_overrides[db_session]()
    db=next(generator)
    try:
        session=db.scalar(select(LoginSession).where(LoginSession.token_hash==digest(token)))
        membership=db.scalar(select(Membership).where(Membership.user_id==session.user_id))
        membership.role=role;session.selected_role=role;db.commit()
    finally: generator.close()

@pytest.mark.parametrize('role,allowed,denied', [
 ('admin', ['/dashboard/users','/dashboard/settings','/dashboard/inventory','/dashboard/machines/new'], []),
 ('manager', ['/dashboard/inventory','/dashboard/preventive','/dashboard/breakdowns','/dashboard/fault-reports','/dashboard/maintenance/new','/dashboard/machines/new'], ['/dashboard/users','/dashboard/settings']),
 ('technician', ['/dashboard/maintenance','/dashboard/checklists','/dashboard/fault-reports','/dashboard/parts-requests','/dashboard/task-history'], ['/dashboard/users','/dashboard/settings','/dashboard/inventory','/dashboard/machines/new','/dashboard/maintenance/new','/dashboard/reports']),
 ('viewer', ['/dashboard','/dashboard/machines','/dashboard/maintenance','/dashboard/reports'], ['/dashboard/users','/dashboard/settings','/dashboard/inventory','/dashboard/machines/new','/dashboard/maintenance/new','/dashboard/maintenance/1/edit','/dashboard/fault-reports']),
])
def test_server_navigation_by_role(client_and_users, role, allowed, denied):
    client,tokens=client_and_users; auth(client,tokens[0]);switch_role(tokens[0],role)
    nav=client.get('/api/access/navigation'); assert nav.status_code==200 and nav.json()['role']==role
    if role == 'technician':
        assert 'today' in nav.json()['allowed'] and 'task_history' in nav.json()['allowed']
    else:
        assert 'today' not in nav.json()['allowed'] and 'task_history' not in nav.json()['allowed']
        denied = denied + ['/dashboard/today', '/dashboard/task-history']
    for path in allowed: assert client.get('/api/access/route',params={'path':path}).status_code==200, path
    for path in denied: assert client.get('/api/access/route',params={'path':path}).status_code==403, path
    assert client.get('/api/access/route',params={'path':'/dashboard/unknown'}).status_code==404

@pytest.mark.parametrize('role,write_status,admin_status', [('admin',201,200),('manager',201,403),('technician',403,403),('viewer',403,403)])
def test_role_api_permissions(client_and_users,machine,role,write_status,admin_status):
    client,tokens=client_and_users;auth(client,tokens[0]);switch_role(tokens[0],role)
    assert client.get('/api/machines').status_code==200
    assert client.get('/api/work-orders').status_code==200
    assert client.get('/api/organizations/members').status_code==admin_status
    assert client.post('/api/machines',json=machine).status_code==write_status
    assert client.get('/api/employee-activations/pending').status_code==admin_status
    if role in ('technician','viewer'):
        assert client.post('/api/work-orders',json={'machine_id':1,'title':'Forbidden','order_type':'inspection'}).status_code==403

def test_access_requires_active_session(client_and_users):
    client,_=client_and_users
    assert client.get('/api/access/navigation').status_code==401
    assert client.get('/api/access/route',params={'path':'/dashboard'}).status_code==401

def test_technician_only_assigned_records_and_edit_route(client_and_users,machine):
    from test_work_orders import set_session_role
    client,tokens=client_and_users
    auth(client,tokens[0]); org=client.get('/api/organizations/current').json()
    first=client.post('/api/machines',json=machine).json()['id']
    second=client.post('/api/machines',json={**machine,'asset_code':'AC-02'}).json()['id']
    auth(client,tokens[1]);tech=client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]);assert client.post('/api/organizations/invitations',json={'email':tech['email'],'role':'technician'}).status_code==200
    auth(client,tokens[1]);inv=client.get('/api/organizations/invitations').json()[0]
    assert client.post(f"/api/organizations/invitations/{inv['id']}/accept").status_code==200
    auth(client,tokens[0]);payload={'machine_id':first,'title':'Assigned','order_type':'inspection','priority':'medium','status':'assigned','assigned_user_id':tech['id']}
    assigned=client.post('/api/work-orders',json=payload);assert assigned.status_code==201,assigned.text
    unassigned=client.post('/api/work-orders',json={**payload,'machine_id':second,'title':'Private','status':'open','assigned_user_id':None});assert unassigned.status_code==201
    auth(client,tokens[1]);set_session_role(tokens[1],'technician');assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    assert client.get('/api/machines').json()['total']==1
    assert client.get(f'/api/machines/{second}').status_code==404
    assert client.get('/api/work-orders').json()['total']==1
    assert client.get(f"/api/work-orders/{unassigned.json()['id']}").status_code==404
    assert client.get('/api/access/route',params={'path':f"/dashboard/maintenance/{assigned.json()['id']}/edit"}).status_code==200
    assert client.get('/api/access/route',params={'path':f"/dashboard/maintenance/{unassigned.json()['id']}/edit"}).status_code==404
    assert client.put(f"/api/work-orders/{assigned.json()['id']}",json={**payload,'title':'Changed by technician'}).status_code==403

@pytest.mark.parametrize('role,expected',[('admin',201),('manager',201),('technician',403),('viewer',403)])
def test_role_work_order_creation(client_and_users,machine,role,expected):
    client,tokens=client_and_users;auth(client,tokens[0])
    machine_id=client.post('/api/machines',json=machine).json()['id']
    switch_role(tokens[0],role)
    response=client.post('/api/work-orders',json={'machine_id':machine_id,'title':'Inspection','order_type':'inspection'})
    assert response.status_code==expected, response.text

def test_due_date_filter_and_assigned_scope(client_and_users, machine):
    from test_work_orders import set_session_role
    client,tokens=client_and_users;auth(client,tokens[0]);org=client.get('/api/organizations/current').json()
    mid=client.post('/api/machines',json=machine).json()['id']
    auth(client,tokens[1]); tech=client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]);assert client.post('/api/organizations/invitations',json={'email':tech['email'],'role':'technician'}).status_code==200
    auth(client,tokens[1]);inv=client.get('/api/organizations/invitations').json()[0];assert client.post(f"/api/organizations/invitations/{inv['id']}/accept").status_code==200
    auth(client,tokens[0]);base={'machine_id':mid,'title':'Scheduled','order_type':'inspection','priority':'medium','status':'assigned','assigned_user_id':tech['id']}
    assert client.post('/api/work-orders',json={**base,'due_date':'2026-11-22'}).status_code==201
    assert client.post('/api/work-orders',json={**base,'due_date':'2026-11-23'}).status_code==201
    assert client.post('/api/work-orders',json={**base,'due_date':'2026-11-22','assigned_user_id':None,'status':'open'}).status_code==201
    auth(client,tokens[1]);set_session_role(tokens[1],'technician');assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    result=client.get('/api/work-orders',params={'due_date':'2026-11-22'});assert result.status_code==200 and result.json()['total']==1
    assert client.get('/api/work-orders',params={'due_date':'2026-11-23'}).json()['total']==1
    assert client.get('/api/work-orders',params={'due_date':'bad-date'}).status_code==422

def test_new_navigation_role_scopes(client_and_users):
    client,tokens=client_and_users;auth(client,tokens[0])
    for role,path,code in [('admin','/dashboard/billing',404),('manager','/dashboard/team-performance',200),('manager','/dashboard/billing',404),('viewer','/dashboard/calendar',200),('viewer','/dashboard/breakdowns',200),('viewer','/dashboard/audit-logs',403),('technician','/dashboard/today',200),('technician','/dashboard/job-notes',200),('technician','/dashboard/calendar',403)]:
        switch_role(tokens[0],role)
        assert client.get('/api/access/route',params={'path':path}).status_code==code,(role,path)
