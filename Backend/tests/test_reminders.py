"""Live reminder visibility and status transitions using rolled-back records."""
from datetime import timedelta

import pytest
from main import now
from test_machines import auth, client_and_users, machine
from test_role_navigation import switch_role
from test_work_orders import set_session_role


def create_order(client, machine_id, title, due_date=None, **fields):
    data = {'machine_id': machine_id, 'title': title, 'order_type': 'inspection', 'due_date': due_date, **fields}
    result = client.post('/api/work-orders', json=data)
    assert result.status_code == 201, result.text
    return result.json()


def test_admin_due_reminders_update_with_work_order_status(client_and_users, machine):
    client, tokens = client_and_users
    assert client.get('/api/reminders').status_code == 401
    auth(client, tokens[0])
    machine_id = client.post('/api/machines', json=machine).json()['id']
    today = now().date()
    overdue = create_order(client, machine_id, 'Overdue', (today - timedelta(days=1)).isoformat())
    due = create_order(client, machine_id, 'Due today', today.isoformat())
    create_order(client, machine_id, 'Future', (today + timedelta(days=1)).isoformat())
    create_order(client, machine_id, 'No date')
    create_order(client, machine_id, 'Completed', today.isoformat(), status='completed')
    result = client.get('/api/reminders').json()
    assert result['total'] == 2
    assert [(item['work_order_id'], item['kind']) for item in result['items']] == [(overdue['id'], 'overdue'), (due['id'], 'due_today')]
    paged = client.get('/api/reminders', params={'page': 2, 'page_size': 1}).json()
    assert paged['total'] == 2 and paged['items'][0]['work_order_id'] == due['id']
    update = {'machine_id': machine_id, 'title': 'Overdue', 'order_type': 'inspection',
              'due_date': overdue['due_date'], 'status': 'completed'}
    assert client.put(f"/api/work-orders/{overdue['id']}", json=update).status_code == 200
    assert client.get('/api/reminders').json()['total'] == 1


@pytest.mark.parametrize('role,expected', [('admin', 200), ('manager', 200), ('technician', 200), ('viewer', 403)])
def test_reminders_require_authorized_role(client_and_users, role, expected):
    client, tokens = client_and_users; auth(client, tokens[0]); switch_role(tokens[0], role)
    assert client.get('/api/reminders').status_code == expected
    assert client.get('/api/access/route', params={'path': '/dashboard/notifications'}).status_code == expected


def test_technician_only_sees_own_assignments_and_other_organizations_are_isolated(client_and_users, machine):
    client, tokens = client_and_users
    auth(client, tokens[0]); org = client.get('/api/organizations/current').json()
    machine_id = client.post('/api/machines', json=machine).json()['id']
    auth(client, tokens[1]); tech = client.get('/api/organizations/members').json()[0]
    assert client.get('/api/reminders').json()['total'] == 0
    auth(client, tokens[0])
    assert client.post('/api/organizations/invitations', json={'email': tech['email'], 'role': 'technician'}).status_code == 200
    auth(client, tokens[1]); invitation = client.get('/api/organizations/invitations').json()[0]
    assert client.post(f"/api/organizations/invitations/{invitation['id']}/accept").status_code == 200
    auth(client, tokens[0])
    assigned = create_order(client, machine_id, 'My task', None, status='assigned', assigned_user_id=tech['id'])
    create_order(client, machine_id, 'Unassigned overdue', (now().date() - timedelta(days=1)).isoformat())
    create_order(client, machine_id, 'Finished task', None, status='completed', assigned_user_id=tech['id'])
    auth(client, tokens[1]); set_session_role(tokens[1], 'technician')
    assert client.post(f"/api/organizations/{org['id']}/select").status_code == 200
    response = client.get('/api/reminders')
    assert response.status_code == 200 and response.json()['total'] == 1
    assert response.json()['items'][0]['work_order_id'] == assigned['id']
    assert response.json()['items'][0]['kind'] == 'assigned'
    assert client.get('/api/reminders', params={'page_size': 0}).status_code == 422
