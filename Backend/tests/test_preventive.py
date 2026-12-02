"""Preventive schedules use isolated organizations and rolled-back test data."""
from datetime import timedelta

import pytest
from main import now
from test_machines import auth, client_and_users, machine
from test_role_navigation import switch_role


def schedule(machine_id, **changes):
    return {'machine_id': machine_id, 'title': 'Inspect drive', 'description': 'Check belt',
            'priority': 'high', 'interval_days': 30, 'next_due': now().date().isoformat(),
            'active': True, **changes}


def test_schedule_create_edit_generate_and_duplicate_guard(client_and_users, machine):
    client, tokens = client_and_users
    assert client.get('/api/preventive').status_code == 401
    auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    data = schedule(machine_id)
    result = client.post('/api/preventive', json=data)
    assert result.status_code == 201, result.text
    item = result.json()
    assert item['due'] and item['machine_id'] == machine_id
    assert client.get('/api/preventive', params={'state': 'due', 'search': 'drive'}).json()['total'] == 1
    assert client.get('/api/preventive', params={'state': 'upcoming'}).json()['total'] == 0
    edited = client.put(f"/api/preventive/{item['id']}", json={**data, 'title': 'Inspect drive belt'})
    assert edited.status_code == 200 and edited.json()['title'] == 'Inspect drive belt'
    created = client.post(f"/api/preventive/{item['id']}/generate")
    assert created.status_code == 201, created.text
    order = client.get(f"/api/work-orders/{created.json()['work_order_id']}").json()
    assert order['order_type'] == 'preventive' and order['status'] == 'open'
    assert order['assigned_user_id'] is None and order['machine_id'] == machine_id
    assert order['due_date'] == data['next_due'] and order['title'] == 'Inspect drive belt'
    assert created.json()['next_due'] == (now().date() + timedelta(days=30)).isoformat()
    assert client.post(f"/api/preventive/{item['id']}/generate").status_code == 409
    assert client.put(f"/api/preventive/{item['id']}", json=data).status_code == 200
    assert client.post(f"/api/preventive/{item['id']}/generate").status_code == 409
    assert client.get('/api/work-orders').json()['total'] == 1


def test_validation_pause_archived_and_pagination(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    data = schedule(machine_id)
    for invalid in ({'interval_days': 0}, {'title': '   '}, {'priority': 'urgent'}, {'next_due': 'invalid'}):
        assert client.post('/api/preventive', json={**data, **invalid}).status_code == 422
    paused = client.post('/api/preventive', json={**data, 'active': False}).json()
    assert client.post(f"/api/preventive/{paused['id']}/generate").status_code == 409
    assert client.get('/api/preventive', params={'state': 'paused'}).json()['total'] == 1
    active = client.post('/api/preventive', json={**data, 'title': 'Second'}).json()
    assert client.get('/api/preventive', params={'page_size': 1, 'page': 2}).json()['total'] == 2
    assert client.post(f'/api/machines/{machine_id}/archive').status_code == 200
    assert client.post(f"/api/preventive/{active['id']}/generate").status_code == 409
    assert client.put(f"/api/preventive/{active['id']}", json={**data, 'active': False}).status_code == 200
    assert client.post('/api/preventive', json=data).status_code == 409


@pytest.mark.parametrize('role,expected', [('admin', 201), ('manager', 201), ('technician', 403), ('viewer', 403)])
def test_role_permissions(client_and_users, machine, role, expected):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    switch_role(tokens[0], role)
    assert client.get('/api/preventive').status_code == (200 if role in ('admin', 'manager') else 403)
    assert client.post('/api/preventive', json=schedule(machine_id)).status_code == expected


def test_organization_isolation(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    item = client.post('/api/preventive', json=schedule(machine_id)).json()
    auth(client, tokens[1])
    assert client.get('/api/preventive').json()['total'] == 0
    assert client.post('/api/preventive', json=schedule(machine_id)).status_code == 404
    assert client.put(f"/api/preventive/{item['id']}", json=schedule(machine_id)).status_code == 404
    assert client.post(f"/api/preventive/{item['id']}/generate").status_code == 404
