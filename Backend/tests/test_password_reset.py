"""Password reset integration tests; database changes are rolled back."""
import re
import secrets
from datetime import timedelta

from sqlalchemy import select

import main
import password_reset
from main import User, app, db_session, hash_password
from organizations import Membership, Organization
from test_machines import client_and_users


def make_account():
    generator = app.dependency_overrides[db_session]()
    db = next(generator)
    email = f'reset-{secrets.token_hex(8)}@example.com'
    user = User(email=email, company='Test', full_name='Test', password_hash=hash_password('OldPass1!'), verified=True)
    organization = Organization(name='Test')
    db.add_all([user, organization]); db.flush()
    db.add(Membership(user_id=user.id, organization_id=organization.id, role='admin', active=True))
    db.commit(); generator.close()
    return email


def test_reset_changes_password_once_and_revokes_sessions(client_and_users, monkeypatch):
    client, _ = client_and_users
    email = make_account()
    sent = []
    monkeypatch.setattr(password_reset, 'send_email', lambda *args: sent.append(args))
    client.cookies.clear()
    assert client.post('/api/auth/login', json={'email': email, 'password': 'OldPass1!', 'role': 'admin'}).status_code == 200
    response = client.post('/api/auth/password-reset/request', json={'email': email})
    assert response.status_code == 200 and len(sent) == 1
    token = re.search(r'/reset-password#([^\s]+)', sent[0][2]).group(1)
    assert 'OldPass1!' not in sent[0][2]
    assert client.post('/api/auth/password-reset/confirm', json={'token': token, 'password': 'weak'}).status_code == 422
    assert client.post('/api/auth/password-reset/confirm', json={'token': token, 'password': 'NewPass2!'}).status_code == 200
    assert client.get('/api/auth/session').status_code == 401
    assert client.post('/api/auth/password-reset/confirm', json={'token': token, 'password': 'NewPass2!'}).status_code == 400
    client.cookies.clear()
    assert client.post('/api/auth/login', json={'email': email, 'password': 'OldPass1!', 'role': 'admin'}).status_code == 401
    assert client.post('/api/auth/login', json={'email': email, 'password': 'NewPass2!', 'role': 'admin'}).status_code == 200


def test_unknown_email_and_cooldown_use_same_message(client_and_users, monkeypatch):
    client, _ = client_and_users
    email = make_account()
    sent = []
    monkeypatch.setattr(password_reset, 'send_email', lambda *args: sent.append(args))
    known = client.post('/api/auth/password-reset/request', json={'email': email})
    repeated = client.post('/api/auth/password-reset/request', json={'email': email})
    unknown = client.post('/api/auth/password-reset/request', json={'email': f'{secrets.token_hex(8)}@example.com'})
    assert known.status_code == repeated.status_code == unknown.status_code == 200
    assert known.json() == repeated.json() == unknown.json()
    assert len(sent) == 1


def test_expired_and_replaced_links_are_rejected(client_and_users, monkeypatch):
    client, _ = client_and_users
    email = make_account()
    sent = []
    monkeypatch.setattr(password_reset, 'send_email', lambda *args: sent.append(args))
    client.post('/api/auth/password-reset/request', json={'email': email})
    old_token = re.search(r'/reset-password#([^\s]+)', sent[-1][2]).group(1)
    generator = app.dependency_overrides[db_session](); db = next(generator)
    item = db.scalar(select(password_reset.PasswordReset).where(password_reset.PasswordReset.email_hash == main.digest('password-reset-email:' + email)))
    item.expires_at = main.now() - timedelta(seconds=1)
    item.requested_at = main.now() - timedelta(minutes=2)
    db.commit(); generator.close()
    assert client.post('/api/auth/password-reset/confirm', json={'token': old_token, 'password': 'NewPass2!'}).status_code == 400
    client.post('/api/auth/password-reset/request', json={'email': email})
    new_token = re.search(r'/reset-password#([^\s]+)', sent[-1][2]).group(1)
    assert client.post('/api/auth/password-reset/confirm', json={'token': old_token, 'password': 'NewPass2!'}).status_code == 400
    assert client.post('/api/auth/password-reset/confirm', json={'token': new_token, 'password': 'NewPass2!'}).status_code == 200


def test_mail_failure_does_not_reveal_account(client_and_users, monkeypatch):
    client, _ = client_and_users
    email = make_account()
    def fail(*args): raise OSError('mail unavailable')
    monkeypatch.setattr(password_reset, 'send_email', fail)
    response = client.post('/api/auth/password-reset/request', json={'email': email})
    assert response.status_code == 200
    assert response.json()['message'] == password_reset.GENERIC_MESSAGE
