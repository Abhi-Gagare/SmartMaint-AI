"""Calendar reads use existing organization-scoped maintenance data."""
from datetime import timedelta

import pytest
from main import now
from test_machines import auth, client_and_users, machine
from test_preventive import schedule
from test_role_navigation import switch_role


def dates():
    today = now().date()
    return {'start': (today - timedelta(days=5)).isoformat(), 'end': (today + timedelta(days=5)).isoformat()}


def test_calendar_reads_real_records_and_filters_dates(client_and_users, machine):
    client, tokens = client_and_users
    assert client.get('/api/maintenance-calendar', params=dates()).status_code == 401
    auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    today = now().date().isoformat()
    order = client.post('/api/work-orders', json={'machine_id': machine_id, 'title': 'Inspect', 'order_type': 'inspection', 'due_date': today}).json()
    active = client.post('/api/preventive', json=schedule(machine_id)).json()
    client.post('/api/preventive', json=schedule(machine_id, title='Paused', active=False))
    client.post('/api/work-orders', json={'machine_id': machine_id, 'title': 'No date', 'order_type': 'inspection'})
    response = client.get('/api/maintenance-calendar', params=dates())
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['truncated'] is False and len(result['events']) == 2
    assert {(e['kind'], e['id']) for e in result['events']} == {('work_order', order['id']), ('schedule', active['id'])}
    assert all(e['date'] == today and e['machine_name'] == machine['name'] for e in result['events'])
    assert client.get('/api/maintenance-calendar', params={'start': '2000-01-01', 'end': '2000-01-31'}).json()['events'] == []


def test_generated_order_and_next_schedule_are_current(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    item = client.post('/api/preventive', json=schedule(machine_id, interval_days=3)).json()
    generated = client.post(f"/api/preventive/{item['id']}/generate").json()
    events = client.get('/api/maintenance-calendar', params=dates()).json()['events']
    order = next(event for event in events if event['kind'] == 'work_order')
    upcoming = next(event for event in events if event['kind'] == 'schedule')
    assert order['id'] == generated['work_order_id']
    assert upcoming['date'] == generated['next_due']


@pytest.mark.parametrize('role,status', [('admin', 200), ('manager', 200), ('viewer', 200), ('technician', 403)])
def test_calendar_role_permissions(client_and_users, role, status):
    client, tokens = client_and_users; auth(client, tokens[0]); switch_role(tokens[0], role)
    assert client.get('/api/maintenance-calendar', params=dates()).status_code == status
    if role == 'viewer':
        assert client.post('/api/preventive', json={}).status_code == 403


def test_calendar_organization_isolation_and_range(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    client.post('/api/preventive', json=schedule(machine_id))
    client.post('/api/work-orders', json={'machine_id': machine_id, 'title': 'Private', 'order_type': 'inspection', 'due_date': now().date().isoformat()})
    auth(client, tokens[1])
    assert client.get('/api/maintenance-calendar', params=dates()).json()['events'] == []
    assert client.get('/api/maintenance-calendar', params={'start': '2026-12-02', 'end': '2026-12-01'}).status_code == 422
    assert client.get('/api/maintenance-calendar', params={'start': '2026-01-01', 'end': '2026-04-05'}).status_code == 422
    assert client.get('/api/maintenance-calendar', params={'start': 'bad', 'end': '2026-01-01'}).status_code == 422


def test_viewer_sees_calendar_and_truncation_is_reported(client_and_users, machine, monkeypatch):
    import maintenance_calendar
    client, tokens = client_and_users; auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    payload = {'machine_id': machine_id, 'title': 'Scheduled', 'order_type': 'inspection', 'due_date': now().date().isoformat()}
    assert client.post('/api/work-orders', json=payload).status_code == 201
    assert client.post('/api/work-orders', json=payload).status_code == 201
    assert client.post('/api/preventive', json=schedule(machine_id)).status_code == 201
    monkeypatch.setattr(maintenance_calendar, 'MAX_PER_TYPE', 1)
    switch_role(tokens[0], 'viewer')
    result = client.get('/api/maintenance-calendar', params=dates())
    assert result.status_code == 200 and result.json()['truncated'] is True
    assert {event['kind'] for event in result.json()['events']} == {'work_order', 'schedule'}
