"""PostgreSQL integration tests. All test data is rolled back after each test."""
from datetime import timedelta
import secrets
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from main import Base, LoginSession, User, app, db_session, digest, engine, now
from organizations import Organization, Membership

@pytest.fixture
def client_and_users(monkeypatch):
    monkeypatch.setattr('employee_activation.send_employee_welcome', lambda *args: True)
    monkeypatch.setattr('organizations.send_employee_welcome', lambda *args: True)
    connection = engine.connect()
    transaction = connection.begin()
    setup = Session(bind=connection, join_transaction_mode='create_savepoint')
    marker = secrets.token_hex(8)
    users = [User(email=f'{marker}-{n}@example.com', company='Test', full_name='Test', password_hash='unused', verified=True) for n in (1, 2)]
    setup.add_all(users); setup.flush()
    orgs = [Organization(name='Test org') for _ in users]
    setup.add_all(orgs); setup.flush()
    setup.add_all([Membership(organization_id=o.id, user_id=u.id, role='admin') for o,u in zip(orgs,users)])
    tokens = [secrets.token_urlsafe(32) for _ in users]
    for user, token in zip(users, tokens): setup.add(LoginSession(token_hash=digest(token), user_id=user.id, expires=now()+timedelta(hours=1), selected_role='admin'))
    setup.commit(); setup.close()
    def override():
        with Session(bind=connection, join_transaction_mode='create_savepoint') as db: yield db
    app.dependency_overrides[db_session] = override
    with TestClient(app, raise_server_exceptions=True) as client:
        yield client, tokens
    app.dependency_overrides.clear()
    transaction.rollback(); connection.close()

@pytest.fixture
def machine():
    return {'name':'Air Compressor', 'asset_code':'AC-01', 'machine_type':'Compressor', 'manufacturer':'Maker', 'model_number':'M1', 'serial_number':'S1', 'installation_date':'2022-04-01', 'location':'Plant A', 'department':'Utilities', 'operational_status':'operational', 'description':'Test record'}

def auth(client, token): client.cookies.set('smartmaint_session', token)

def test_crud_persistence_and_archiving(client_and_users, machine):
    client, tokens = client_and_users
    assert client.get('/api/machines').status_code == 401
    auth(client, tokens[0])
    result = client.post('/api/machines', json=machine)
    assert result.status_code == 201, result.text
    created = result.json(); identifier = created['id']
    assert created['asset_code'] == 'AC-01' and created['archived'] is False
    assert client.get(f'/api/machines/{identifier}').json()['description'] == 'Test record'
    assert client.post('/api/machines', json={**machine, 'asset_code':'ac-01'}).status_code == 409
    changed = {**machine, 'name':'Updated compressor', 'operational_status':'maintenance'}
    assert client.put(f'/api/machines/{identifier}', json=changed).status_code == 200
    assert client.get(f'/api/machines/{identifier}').json()['name'] == 'Updated compressor'
    assert client.get('/api/machines', params={'search':'Updated', 'operational_status':'maintenance'}).json()['total'] == 1
    archive = client.post(f'/api/machines/{identifier}/archive')
    assert archive.status_code == 200 and archive.json()['archived_at']
    assert client.get('/api/machines').json()['total'] == 0
    assert client.get('/api/machines', params={'archived':'true'}).json()['total'] == 1
    assert client.get(f'/api/machines/{identifier}').json()['archived'] is True
    assert client.put(f'/api/machines/{identifier}', json=changed).status_code == 409

def test_account_isolation_and_validation(client_and_users, machine):
    client, tokens = client_and_users
    auth(client, tokens[0]); created = client.post('/api/machines', json=machine).json(); identifier = created['id']
    auth(client, tokens[1])
    assert client.get('/api/machines').json()['total'] == 0
    assert client.get(f'/api/machines/{identifier}').status_code == 404
    assert client.put(f'/api/machines/{identifier}', json=machine).status_code == 404
    assert client.post(f'/api/machines/{identifier}/archive').status_code == 404
    assert client.post('/api/machines', json=machine).status_code == 201
    assert client.post('/api/machines', json={**machine, 'asset_code':'invalid code'}).status_code == 422
    assert client.post('/api/machines', json={**machine, 'operational_status':'unknown'}).status_code == 422
    assert client.get('/api/machines', params={'page':0}).status_code == 422

def test_search_and_pagination(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    for index in range(3):
        assert client.post('/api/machines', json={**machine, 'asset_code':f'M-{index}', 'name':f'Pump {index}'}).status_code == 201
    assert client.get('/api/machines', params={'search':'Pump', 'page_size':2, 'page':1}).json()['total'] == 3
    assert len(client.get('/api/machines', params={'search':'Pump', 'page_size':2, 'page':2}).json()['items']) == 1
    assert client.get('/api/machines', params={'search':'%'}).json()['total'] == 0

def test_private_machine_images(client_and_users, machine):
    from io import BytesIO
    from PIL import Image
    client, tokens = client_and_users
    auth(client, tokens[0]); identifier = client.post('/api/machines', json=machine).json()['id']
    assert client.get(f'/api/machines/{identifier}').json()['has_image'] is False
    image = BytesIO(); Image.new('RGB', (3, 3), 'blue').save(image, format='PNG'); content = image.getvalue()
    assert client.put(f'/api/machines/{identifier}/image', content=content, headers={'content-type':'image/png'}).status_code == 200
    response = client.get(f'/api/machines/{identifier}/image')
    assert response.status_code == 200 and response.content == content
    assert client.get(f'/api/machines/{identifier}').json()['has_image'] is True
    assert client.put(f'/api/machines/{identifier}/image', content=b'not an image', headers={'content-type':'image/png'}).status_code == 400
    assert client.put(f'/api/machines/{identifier}/image', content=content, headers={'content-type':'image/svg+xml'}).status_code == 415
    assert client.put(f'/api/machines/{identifier}/image', content=b'x' * (5 * 1024 * 1024 + 1), headers={'content-type':'image/png'}).status_code == 413
    auth(client, tokens[1])
    assert client.get(f'/api/machines/{identifier}/image').status_code == 404
    assert client.put(f'/api/machines/{identifier}/image', content=content, headers={'content-type':'image/png'}).status_code == 404
    assert client.delete(f'/api/machines/{identifier}/image').status_code == 404
    auth(client, tokens[0])
    assert client.delete(f'/api/machines/{identifier}/image').status_code == 204
    assert client.get(f'/api/machines/{identifier}').json()['has_image'] is False
    assert client.get(f'/api/machines/{identifier}/image').status_code == 404
