"""Login and health checks against the configured PostgreSQL test database."""
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from test_machines import client_and_users
from main import User, app, db_session, hash_password
from organizations import Membership, Organization


@pytest.mark.parametrize('role', ['admin', 'manager', 'technician', 'viewer'])
def test_each_role_can_sign_in_and_rejects_wrong_role(client_and_users, role):
    client, _ = client_and_users
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    email = f'login-{secrets.token_hex(8)}@example.com'
    org = Organization(name='Login test')
    user = User(email=email, company='Login test', full_name='Test user',
                password_hash=hash_password('StrongPass1!'), verified=True)
    db.add_all([org, user])
    db.flush()
    db.add(Membership(user_id=user.id, organization_id=org.id, role=role, active=True))
    db.commit()
    generator.close()

    client.cookies.clear()
    login = {'email': email, 'password': 'StrongPass1!', 'role': role}
    assert client.post('/api/auth/login', json={**login, 'password': 'WrongPass1!'}).status_code == 401
    other_role = 'viewer' if role != 'viewer' else 'admin'
    assert client.post('/api/auth/login', json={**login, 'role': other_role}).status_code == 401
    response = client.post('/api/auth/login', json=login)
    assert response.status_code == 200, response.text
    assert client.get('/api/auth/session').json()['role'] == role
    assert client.post('/api/auth/logout').status_code == 200
    assert client.get('/api/auth/session').status_code == 401


def test_health_checks_database(client_and_users):
    client, _ = client_and_users
    response = client.get('/api/health')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok', 'database': 'connected'}


def test_database_failure_returns_safe_service_unavailable():
    def unavailable():
        raise OperationalError('connection', {}, Exception('database unavailable'))
        yield

    app.dependency_overrides[db_session] = unavailable
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post('/api/auth/login', json={
                'email': 'example@example.com', 'password': 'example', 'role': 'admin',
            })
            assert response.status_code == 503
            assert 'unavailable' in response.json()['detail']
            assert 'example@example.com' not in response.text
    finally:
        app.dependency_overrides.pop(db_session, None)
