"""Inventory access and ledger tests use rolled-back PostgreSQL transactions."""
from decimal import Decimal

import pytest
from test_machines import auth, client_and_users
from test_role_navigation import switch_role


def part(**values):
    return {'code':'BELT-01', 'name':'Drive belt', 'unit':'pieces', 'reorder_level':'2', **values}


def test_inventory_stock_ledger_low_stock_and_archiving(client_and_users):
    client, tokens = client_and_users
    assert client.get('/api/inventory').status_code == 401
    auth(client, tokens[0])
    response = client.post('/api/inventory', json=part())
    assert response.status_code == 201, response.text
    item = response.json(); identifier = item['id']
    assert Decimal(item['quantity']) == 0 and item['low_stock']
    assert client.post('/api/inventory', json=part(code='belt-01')).status_code == 409
    added = client.post(f'/api/inventory/{identifier}/adjustments', json={'quantity_change':'5.500', 'reason':'Delivery'})
    assert added.status_code == 201 and Decimal(added.json()['balance_after']) == Decimal('5.500')
    removed = client.post(f'/api/inventory/{identifier}/adjustments', json={'quantity_change':'-3.500', 'reason':'Repair'})
    assert removed.status_code == 201 and Decimal(removed.json()['balance_after']) == 2
    assert client.get('/api/inventory', params={'state':'low'}).json()['total'] == 1
    assert client.post(f'/api/inventory/{identifier}/adjustments', json={'quantity_change':'-2.001', 'reason':'Too much'}).status_code == 400
    history = client.get(f'/api/inventory/{identifier}/movements').json()
    assert history['total'] == 2 and history['items'][0]['reason'] == 'Repair' and history['items'][0]['created_by']
    assert Decimal(client.get(f'/api/inventory/{identifier}').json()['quantity']) == 2
    assert client.put(f'/api/inventory/{identifier}', json=part(unit='litres')).status_code == 409
    assert client.put(f'/api/inventory/{identifier}', json=part(name='Updated belt')).status_code == 200
    assert client.post(f'/api/inventory/{identifier}/archive').status_code == 200
    assert client.post(f'/api/inventory/{identifier}/adjustments', json={'quantity_change':'1','reason':'Delivery'}).status_code == 409
    assert client.get('/api/inventory', params={'state':'archived'}).json()['total'] == 1
    assert client.get(f'/api/inventory/{identifier}/movements').json()['total'] == 2
    assert client.post(f'/api/inventory/{identifier}/restore').status_code == 200


def test_inventory_validation_and_pagination(client_and_users):
    client, tokens = client_and_users; auth(client, tokens[0])
    for invalid in ({'code':'bad code'}, {'name':' '}, {'unit':' '}, {'reorder_level':'-1'}, {'quantity': '9'}):
        assert client.post('/api/inventory', json=part(**invalid)).status_code == 422
    identifier = client.post('/api/inventory', json=part()).json()['id']
    for change in ({'quantity_change':'0','reason':'A'}, {'quantity_change':'1.0001','reason':'A'}, {'quantity_change':'1','reason':' '}):
        assert client.post(f'/api/inventory/{identifier}/adjustments', json=change).status_code == 422
    assert client.post('/api/inventory', json=part(code='OTHER', name='Filter')).status_code == 201
    assert client.get('/api/inventory', params={'search':'belt','page_size':1}).json()['total'] == 1
    assert client.get('/api/inventory', params={'page':2,'page_size':1}).json()['total'] == 2


@pytest.mark.parametrize('role,status', [('admin',201),('manager',201),('technician',403),('viewer',403)])
def test_inventory_permissions(client_and_users, role, status):
    client, tokens = client_and_users; auth(client, tokens[0]); switch_role(tokens[0], role)
    assert client.post('/api/inventory', json=part()).status_code == status
    assert client.get('/api/inventory').status_code == (200 if status == 201 else 403)


def test_inventory_organization_isolation(client_and_users):
    client, tokens = client_and_users; auth(client, tokens[0])
    identifier = client.post('/api/inventory', json=part()).json()['id']
    assert client.post(f'/api/inventory/{identifier}/adjustments', json={'quantity_change':'3','reason':'Delivery'}).status_code == 201
    auth(client, tokens[1])
    assert client.get('/api/inventory').json()['total'] == 0
    assert client.get(f'/api/inventory/{identifier}').status_code == 404
    assert client.get(f'/api/inventory/{identifier}/movements').status_code == 404
    assert client.post(f'/api/inventory/{identifier}/adjustments', json={'quantity_change':'1','reason':'X'}).status_code == 404
    assert client.post('/api/inventory', json=part()).status_code == 201
