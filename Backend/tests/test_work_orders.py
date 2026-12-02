from test_machines import client_and_users, machine, auth

def set_session_role(token, role):
    from main import app, db_session, LoginSession, digest
    from sqlalchemy import select
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    try:
        session = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest(token)))
        session.selected_role = role
        db.commit()
    finally: generator.close()


def test_assignment_and_isolation(client_and_users, machine):
    client, tokens = client_and_users
    auth(client, tokens[0]); me = client.get('/api/organizations/current').json()
    assert client.put(f"/api/organizations/members/{me['user_id']}", json={'role':'admin'}).status_code == 403
    mid = client.post('/api/machines', json=machine).json()['id']
    auth(client,tokens[1]); other=client.get('/api/organizations/current').json(); tech=client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]); data={'machine_id':mid,'title':'Inspect belt','priority':'high','order_type':'inspection','status':'open','checklist':[{'text':'Inspect guard','completed':False}],'labor_hours':'0','repair_cost':'0'}
    assert client.post('/api/work-orders',json={**data,'assigned_user_id':tech['id']}).status_code==400
    inv=client.post('/api/organizations/invitations',json={'email':tech['email'],'role':'technician'}); assert inv.status_code==200, inv.text
    auth(client,tokens[1]); invitations=client.get('/api/organizations/invitations').json(); assert len(invitations)==1
    assert client.post(f"/api/organizations/invitations/{invitations[0]['id']}/accept").status_code==200
    set_session_role(tokens[1], 'technician')
    assert client.post(f"/api/organizations/{me['id']}/select").status_code==200
    assert client.get('/api/machines').json()['total']==0  # No assigned work yet.
    assert client.post('/api/machines',json=machine).status_code==403
    auth(client,tokens[0]); assert client.post(f"/api/organizations/{me['id']}/select").status_code==200
    result=client.post('/api/work-orders',json={**data,'status':'assigned','assigned_user_id':tech['id']}); assert result.status_code==201, result.text
    order=result.json(); assert client.get('/api/work-orders/stats').json()['assigned']==1
    auth(client,tokens[1]); assert client.get('/api/machines').json()['total']==1
    assert client.get(f"/api/work-orders/{order['id']}").status_code==200
    done=client.put(f"/api/work-orders/{order['id']}",json={**data,'status':'completed','assigned_user_id':tech['id'],'labor_hours':'1.5','repair_cost':'20.25','checklist':[{'text':'Inspect guard','completed':True}]}); assert done.status_code==200, done.text
    assert client.get(f"/api/work-orders/{order['id']}").json()['status']=='completed'
    set_session_role(tokens[1], 'admin')
    assert client.post(f"/api/organizations/{other['id']}/select").status_code==200
    assert client.get(f"/api/work-orders/{order['id']}").status_code==404
    assert client.get(f'/api/machines/{mid}').status_code==404

def test_validation(client_and_users,machine):
    client,tokens=client_and_users
    assert client.get('/api/work-orders').status_code==401
    auth(client,tokens[0]); mid=client.post('/api/machines',json=machine).json()['id']
    data={'machine_id':mid,'title':'Check','order_type':'preventive','status':'assigned'}
    assert client.post('/api/work-orders',json=data).status_code==400
    assert client.post('/api/work-orders',json={**data,'status':'open','labor_hours':-1}).status_code==422
    assert client.post('/api/work-orders',json={**data,'status':'open','priority':'urgent'}).status_code==422

def test_viewer_and_invitation_access(client_and_users, machine):
    client, tokens = client_and_users
    auth(client,tokens[1]); viewer = client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]); admin = client.get('/api/organizations/current').json()
    mid=client.post('/api/machines',json=machine).json()['id']
    result=client.post('/api/organizations/invitations',json={'email':viewer['email'],'role':'viewer'}); assert result.status_code==200
    assert client.get('/api/organizations/invitations').json()==[]
    auth(client,tokens[1]); invite=client.get('/api/organizations/invitations').json()[0]
    assert client.post(f"/api/organizations/invitations/{invite['id']}/accept").status_code==200
    set_session_role(tokens[1], 'viewer')
    assert client.post(f"/api/organizations/{admin['id']}/select").status_code==200
    assert client.get(f'/api/machines/{mid}').status_code==200
    assert client.post('/api/work-orders',json={'machine_id':mid,'title':'No','order_type':'inspection'}).status_code==403
    assert client.post('/api/organizations/invitations',json={'email':viewer['email'],'role':'admin'}).status_code==403
    assert client.put(f"/api/organizations/members/{viewer['id']}",json={'role':'admin'}).status_code==403
    assert client.post('/api/organizations/999999999/select').status_code==404

def test_admin_can_revoke_invitation(client_and_users):
    client,tokens=client_and_users
    auth(client,tokens[1]); target=client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]); assert client.post('/api/organizations/invitations',json={'email':target['email'],'role':'technician'}).status_code==200
    pending=client.get('/api/organizations/pending').json(); assert len(pending)==1
    auth(client,tokens[1]); assert client.delete(f"/api/organizations/pending/{pending[0]['id']}").status_code==404
    auth(client,tokens[0]); assert client.delete(f"/api/organizations/pending/{pending[0]['id']}").status_code==200
    auth(client,tokens[1]); assert client.get('/api/organizations/invitations').json()==[]

def test_new_registration_gets_private_organization(client_and_users, monkeypatch):
    import secrets
    import main
    client,_=client_and_users
    monkeypatch.setattr(main, 'send_email', lambda *args, **kwargs: None)
    email=f'new-{secrets.token_hex(6)}@example.com'
    response=client.post('/api/auth/register',json={'email':email,'company':'New company','full_name':'New user','password':'ValidPass1!','terms':True})
    assert response.status_code==200, response.text
    db=next(main.app.dependency_overrides[main.db_session]())
    try:
        from sqlalchemy import select
        from organizations import Membership, Organization
        user=db.scalar(select(main.User).where(main.User.email==email)); assert user is not None
        membership=db.scalar(select(Membership).where(Membership.user_id==user.id)); assert membership and membership.role=='admin'
        assert db.get(Organization,membership.organization_id).name=='New company'
    finally: db.close()
