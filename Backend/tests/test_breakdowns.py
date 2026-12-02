"""Breakdown integration tests run in rolled-back PostgreSQL transactions."""
from datetime import timedelta

import pytest
from main import now
from test_machines import auth, client_and_users, machine
from test_role_navigation import switch_role


def payload(machine_id, **values):
    return {'machine_id': machine_id, 'title': 'Motor failure', 'description': 'Motor stopped',
            'started_at': (now() - timedelta(hours=2)).isoformat(), **values}


def test_record_resolve_and_link_work_order(client_and_users, machine):
    client, tokens = client_and_users
    assert client.get('/api/breakdowns').status_code == 401
    auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    order = client.post('/api/work-orders', json={'machine_id': machine_id, 'title': 'Repair motor', 'order_type': 'corrective'}).json()
    data = payload(machine_id, work_order_id=order['id'])
    created = client.post('/api/breakdowns', json=data)
    assert created.status_code == 201, created.text
    item = created.json()
    assert item['status'] == 'open' and item['downtime_minutes'] is None and item['work_order_number'] == order['number']
    assert client.get(f"/api/breakdowns/{item['id']}").json()['description'] == 'Motor stopped'
    end = (now() - timedelta(hours=1)).isoformat()
    updated = client.put(f"/api/breakdowns/{item['id']}", json={**data, 'ended_at': end, 'resolution': 'Replaced part'})
    assert updated.status_code == 200, updated.text
    assert updated.json()['status'] == 'resolved' and 59.9 <= updated.json()['downtime_minutes'] <= 60.1
    assert client.get('/api/breakdowns', params={'state': 'resolved', 'search': 'motor'}).json()['total'] == 1
    assert client.get('/api/breakdowns', params={'state': 'open'}).json()['total'] == 0
    assert client.get('/api/work-orders', params={'machine_id': machine_id}).json()['total'] == 1


def test_validation_archived_machine_and_link_integrity(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    first = client.post('/api/machines', json=machine).json()['id']
    second = client.post('/api/machines', json={**machine, 'asset_code': 'OTHER-1'}).json()['id']
    order = client.post('/api/work-orders', json={'machine_id': first, 'title': 'Fix', 'order_type': 'corrective'}).json()
    assert client.post('/api/breakdowns', json=payload(second, work_order_id=order['id'])).status_code == 400
    assert client.post('/api/breakdowns', json=payload(first, started_at=(now() + timedelta(days=1)).isoformat())).status_code == 422
    assert client.post('/api/breakdowns', json=payload(first, started_at='2026-01-01T12:00:00')).status_code == 422
    assert client.post('/api/breakdowns', json=payload(first, ended_at=(now() - timedelta(days=1)).isoformat())).status_code == 422
    assert client.post('/api/breakdowns', json=payload(first, description='  ')).status_code == 422
    item = client.post('/api/breakdowns', json=payload(first, work_order_id=order['id'])).json()
    assert client.put(f"/api/work-orders/{order['id']}", json={'machine_id': second, 'title': 'Fix', 'order_type': 'corrective'}).status_code == 409
    assert client.post(f'/api/machines/{first}/archive').status_code == 200
    assert client.post('/api/breakdowns', json=payload(first)).status_code == 409
    assert client.put(f"/api/breakdowns/{item['id']}", json=payload(first, work_order_id=order['id'], resolution='Investigating')).status_code == 200
    assert client.put(f"/api/breakdowns/{item['id']}", json=payload(first)).status_code == 200
    assert client.put(f"/api/work-orders/{order['id']}", json={'machine_id': second, 'title': 'Fix', 'order_type': 'corrective'}).status_code == 200


@pytest.mark.parametrize('role,read_status,write_status', [('admin',200,201),('manager',200,201),('viewer',200,403),('technician',403,403)])
def test_breakdown_role_access(client_and_users, machine, role, read_status, write_status):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    switch_role(tokens[0], role)
    assert client.get('/api/breakdowns').status_code == read_status
    assert client.post('/api/breakdowns', json=payload(machine_id)).status_code == write_status


def test_cross_organization_isolation_and_pagination(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    item = client.post('/api/breakdowns', json=payload(machine_id)).json()
    assert client.get('/api/breakdowns', params={'page_size': 1}).json()['total'] == 1
    auth(client, tokens[1])
    assert client.get('/api/breakdowns').json()['total'] == 0
    assert client.get(f"/api/breakdowns/{item['id']}").status_code == 404
    assert client.put(f"/api/breakdowns/{item['id']}", json=payload(machine_id)).status_code == 404
    assert client.post('/api/breakdowns', json=payload(machine_id)).status_code == 404


def test_viewer_can_read_records_but_cannot_edit(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    item = client.post('/api/breakdowns', json=payload(machine_id)).json()
    switch_role(tokens[0], 'viewer')
    assert client.get('/api/breakdowns').json()['items'][0]['id'] == item['id']
    assert client.get(f"/api/breakdowns/{item['id']}").status_code == 200
    assert client.put(f"/api/breakdowns/{item['id']}", json=payload(machine_id)).status_code == 403
