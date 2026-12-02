import pytest
from test_machines import auth, client_and_users
from test_role_navigation import switch_role


def test_admin_updates_only_current_organization(client_and_users):
    client, tokens = client_and_users
    auth(client, tokens[0])
    original = client.get('/api/organizations/current').json()
    auth(client, tokens[1])
    other = client.get('/api/organizations/current').json()
    auth(client, tokens[0])
    response = client.put('/api/organizations/current', json={'name': '  Updated workspace  '})
    assert response.status_code == 200
    assert response.json()['name'] == 'Updated workspace'
    assert client.get('/api/organizations/current').json()['id'] == original['id']
    assert client.put('/api/organizations/current', json={'name': '   '}).status_code == 422
    assert client.put('/api/organizations/current', json={'name': 'Example', 'role': 'admin'}).status_code == 422
    auth(client, tokens[1])
    assert client.get('/api/organizations/current').json()['name'] == other['name']


@pytest.mark.parametrize('role', ['manager', 'technician', 'viewer'])
def test_non_admin_cannot_update_organization(client_and_users, role):
    client, tokens = client_and_users
    auth(client, tokens[0])
    switch_role(tokens[0], role)
    assert client.put('/api/organizations/current', json={'name': 'Unauthorized'}).status_code == 403
