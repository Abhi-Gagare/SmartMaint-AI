"""Authentication and activation integration checks; data is rolled back."""
import re
import secrets
from datetime import timedelta
from test_machines import client_and_users, auth

def test_admin_registration_and_role_login(client_and_users,monkeypatch):
    import main
    client,_=client_and_users; sent=[]
    monkeypatch.setattr(main,'send_email',lambda *args: sent.append(args))
    email=f'company-{secrets.token_hex(6)}@example.com'
    data={'email':email,'company':'Company','full_name':'Administrator','password':'StrongPass1!','terms':True}
    assert client.post('/api/auth/register',json={**data,'role':'technician'}).status_code==422
    r=client.post('/api/auth/register',json=data); assert r.status_code==200,r.text
    code=re.search(r'code is: (\d{6})',sent[0][2]).group(1)
    assert client.post('/api/auth/verify',json={'email':email,'code':code}).status_code==200
    client.post('/api/auth/logout')
    assert client.post('/api/auth/login',json={'email':email,'password':'StrongPass1!','role':'technician'}).status_code==401
    assert client.post('/api/auth/login',json={'email':email,'password':'StrongPass1!','role':'admin'}).status_code==200
    assert client.get('/api/organizations/current').json()['role']=='admin'

def test_new_employee_activation_and_deactivation(client_and_users,monkeypatch):
    import employee_activation
    client,tokens=client_and_users; auth(client,tokens[0]);sent=[]
    monkeypatch.setattr(employee_activation,'send_email',lambda *args: sent.append(args))
    email=f'employee-{secrets.token_hex(6)}@example.com'
    response=client.post('/api/employee-activations/invite',json={'email':email,'full_name':'Employee','role':'technician','department':'Plant'})
    assert response.status_code==200,response.text
    body=sent[0][2];token=re.search(r'/activate#([^\s]+)',body).group(1)
    assert 'StrongPass1!' not in body
    client.cookies.clear()
    info=client.post('/api/employee-activations/inspect',json={'token':token});assert info.status_code==200 and not info.json()['existing_account']
    result=client.post('/api/employee-activations/activate',json={'token':token,'password':'StrongPass1!'});assert result.status_code==200,result.text
    assert result.json()['welcome_email_sent'] is True
    assert client.post('/api/employee-activations/activate',json={'token':token,'password':'StrongPass1!'}).status_code==400
    assert client.post('/api/auth/login',json={'email':email,'password':'StrongPass1!','role':'admin'}).status_code==401
    login=client.post('/api/auth/login',json={'email':email,'password':'StrongPass1!','role':'technician'});assert login.status_code==200,login.text
    assert client.get('/api/organizations/members').status_code==403
    employee_session=client.cookies.get('smartmaint_session')
    auth(client,tokens[0]);client.cookies.delete('smartmaint_org',domain='testserver.local',path='/')
    members=client.get('/api/organizations/members').json();member=next(m for m in members if m['email']==email)
    assert member['department']=='Plant' and member['active']
    assert client.put(f"/api/organizations/members/{member['id']}/status",json={'active':False}).status_code==200
    client.cookies.clear();auth(client,employee_session)
    assert client.get('/api/auth/session').status_code in (401,403)
    client.cookies.clear()
    assert client.post('/api/auth/login',json={'email':email,'password':'StrongPass1!','role':'technician'}).status_code==401

def test_invalid_expired_and_revoked_activation(client_and_users,monkeypatch):
    import employee_activation
    from main import app, db_session
    from sqlalchemy import select
    client,tokens=client_and_users;auth(client,tokens[0]);sent=[]
    monkeypatch.setattr(employee_activation,'send_email',lambda *args:sent.append(args))
    email=f'expire-{secrets.token_hex(6)}@example.com'
    assert client.post('/api/employee-activations/invite',json={'email':email,'full_name':'A','role':'viewer'}).status_code==200
    token=re.search(r'/activate#([^\s]+)',sent[-1][2]).group(1)
    gen=app.dependency_overrides[db_session]();db=next(gen)
    item=db.scalar(select(employee_activation.EmployeeActivation).where(employee_activation.EmployeeActivation.email==email));item.expires_at=employee_activation.now()-timedelta(seconds=1);db.commit();gen.close()
    assert client.post('/api/employee-activations/activate',json={'token':token,'password':'StrongPass1!'}).status_code==400
    assert client.post('/api/employee-activations/invite',json={'email':email,'full_name':'A','role':'viewer'}).status_code==200
    token=re.search(r'/activate#([^\s]+)',sent[-1][2]).group(1);pending=client.get('/api/employee-activations/pending').json()
    assert client.delete(f"/api/employee-activations/pending/{pending[0]['id']}").status_code==200
    assert client.post('/api/employee-activations/activate',json={'token':token,'password':'StrongPass1!'}).status_code==400

def test_existing_account_invite_cannot_reset_password(client_and_users,monkeypatch):
    import employee_activation
    client,tokens=client_and_users;auth(client,tokens[1]);user=client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]);sent=[];monkeypatch.setattr(employee_activation,'send_email',lambda *args:sent.append(args))
    assert client.post('/api/employee-activations/invite',json={'email':user['email'],'full_name':'Existing','role':'viewer'}).status_code==200
    token=re.search(r'/activate#([^\s]+)',sent[0][2]).group(1)
    assert client.post('/api/employee-activations/activate',json={'token':token,'password':'ChangedPass1!'}).status_code==401
    auth(client,tokens[1]);result=client.post('/api/employee-activations/activate',json={'token':token,'password':'ChangedPass1!'})
    assert result.status_code==200,result.text
    assert client.post('/api/employee-activations/activate',json={'token':token,'password':'ChangedPass1!'}).status_code==400

def test_self_admin_deactivation_and_role_changes_rejected(client_and_users):
    client,tokens=client_and_users;auth(client,tokens[0]);own=client.get('/api/organizations/current').json()['user_id']
    assert client.put(f'/api/organizations/members/{own}/status',json={'active':False}).status_code==403
    assert client.put(f'/api/organizations/members/{own}',json={'role':'viewer'}).status_code==403
    assert client.delete(f'/api/organizations/members/{own}').status_code==403

def test_validation_never_echoes_password(client_and_users):
    client,_=client_and_users
    password='sensitive-short'
    response=client.post('/api/auth/register',json={'email':'invalid','company':'C','full_name':'A','password':password,'terms':True})
    assert response.status_code==422 and password not in response.text

def test_registration_resend_preserves_password_and_company(client_and_users,monkeypatch):
    import main
    from sqlalchemy import select
    from datetime import timedelta
    client,_=client_and_users;monkeypatch.setattr(main,'send_email',lambda *args:None)
    email=f'pending-{secrets.token_hex(6)}@example.com'
    first={'email':email,'company':'First company','full_name':'First name','password':'ValidPass1!','terms':True}
    assert client.post('/api/auth/register',json=first).status_code==200
    gen=main.app.dependency_overrides[main.db_session]();db=next(gen)
    user=db.scalar(select(main.User).where(main.User.email==email));initial=user.password_hash;user.code_sent=main.now()-timedelta(minutes=2);db.commit();gen.close()
    assert client.post('/api/auth/register',json={**first,'company':'Changed company','password':'ChangedPass2!'}).status_code==200
    gen=main.app.dependency_overrides[main.db_session]();db=next(gen)
    user=db.scalar(select(main.User).where(main.User.email==email));assert user.company=='First company' and user.password_hash==initial;gen.close()


def test_admin_edits_and_deactivates_member_with_organization_isolation(client_and_users):
    from main import app, db_session, LoginSession, User, digest
    from organizations import Membership
    from sqlalchemy import select
    client, tokens = client_and_users
    generator = app.dependency_overrides[db_session](); db = next(generator)
    admin_id = db.scalar(select(LoginSession.user_id).where(LoginSession.token_hash == digest(tokens[0])))
    employee_id = db.scalar(select(LoginSession.user_id).where(LoginSession.token_hash == digest(tokens[1])))
    org_id = db.scalar(select(Membership.organization_id).where(Membership.user_id == admin_id))
    db.add(Membership(organization_id=org_id, user_id=employee_id, role='technician', department='Old'))
    db.commit(); generator.close()
    auth(client, tokens[0])
    response = client.put(f'/api/organizations/members/{employee_id}', json={'role':'manager','department':'Utilities'})
    assert response.status_code == 200
    employee = next(m for m in client.get('/api/organizations/members').json() if m['id'] == employee_id)
    assert employee['role'] == 'manager' and employee['department'] == 'Utilities'
    assert client.delete(f'/api/organizations/members/{employee_id}').status_code == 200
    employee = next(m for m in client.get('/api/organizations/members').json() if m['id'] == employee_id)
    assert not employee['active']
    assert client.put(f'/api/organizations/members/{employee_id}/status', json={'active':True}).status_code == 200
    auth(client, tokens[1])
    assert client.put(f'/api/organizations/members/{admin_id}', json={'role':'viewer','department':'Other'}).status_code == 404
    generator = app.dependency_overrides[db_session](); db = next(generator)
    assert db.get(User, employee_id) is not None
    generator.close()


def test_welcome_failure_does_not_undo_activation(client_and_users, monkeypatch):
    import employee_activation
    client, tokens = client_and_users; auth(client, tokens[0]); sent = []
    monkeypatch.setattr(employee_activation, 'send_email', lambda *args: sent.append(args))
    monkeypatch.setattr(employee_activation, 'send_employee_welcome', lambda *args: False)
    email = f'welcome-{secrets.token_hex(6)}@example.com'
    assert client.post('/api/employee-activations/invite', json={'email':email, 'full_name':'Employee', 'role':'viewer'}).status_code == 200
    token = re.search(r'/activate#([^\s]+)', sent[0][2]).group(1)
    result = client.post('/api/employee-activations/activate', json={'token':token, 'password':'StrongPass1!'})
    assert result.status_code == 200 and result.json()['welcome_email_sent'] is False
    assert 'could not be sent' in result.json()['message']
    assert client.post('/api/employee-activations/activate', json={'token':token, 'password':'StrongPass1!'}).status_code == 400
    assert client.post('/api/auth/login', json={'email':email, 'password':'StrongPass1!', 'role':'viewer'}).status_code == 200

def test_employee_welcome_template_escapes_html():
    from email_templates import employee_welcome_email
    text, html = employee_welcome_email('<Employee>', 'Factory & Co', 'manager', 'https://example.com')
    assert 'Maintenance Manager' in text and 'https://example.com/login' in text
    assert '&lt;Employee&gt;' in html and '<Employee>' not in html
    assert 'SmartMaint AI' in html and 'Factory &amp; Co' not in html


def test_accepted_invitation_sends_one_welcome_email(client_and_users, monkeypatch):
    import employee_activation
    client, tokens = client_and_users; auth(client, tokens[0]); invitations = []; welcomed = []
    monkeypatch.setattr(employee_activation, 'send_email', lambda *args: invitations.append(args))
    monkeypatch.setattr(employee_activation, 'send_employee_welcome', lambda *args: welcomed.append(args) or True)
    email = f'employee-{secrets.token_hex(6)}@example.com'
    assert client.post('/api/employee-activations/invite', json={'email':email,'full_name':'New employee','role':'technician'}).status_code == 200
    token = re.search(r'/activate#([^\s]+)', invitations[0][2]).group(1)
    result = client.post('/api/employee-activations/activate', json={'token':token,'password':'StrongPass1!'})
    assert result.status_code == 200 and result.json()['welcome_email_sent'] is True
    assert len(welcomed) == 1 and welcomed[0][0] == email and welcomed[0][1] == 'New employee' and welcomed[0][3] == 'technician'
    assert client.post('/api/employee-activations/activate', json={'token':token,'password':'StrongPass1!'}).status_code == 400
    assert len(welcomed) == 1
