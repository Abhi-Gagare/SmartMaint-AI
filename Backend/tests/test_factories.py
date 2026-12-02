"""Factory management preserves existing machine locations and organization isolation."""
import pytest
from test_machines import auth, client_and_users, machine
from test_role_navigation import switch_role


def data(**changes): return {'code':'PLANT-1','name':'Main plant','address':'Industrial area',**changes}


def test_factory_assignment_preserves_location_and_old_updates(client_and_users,machine):
    client,tokens=client_and_users;assert client.get('/api/factories').status_code==401
    auth(client,tokens[0]);factory=client.post('/api/factories',json=data());assert factory.status_code==201,factory.text
    fid=factory.json()['id'];assert client.post('/api/factories',json=data(code='plant-1')).status_code==409
    created=client.post('/api/machines',json={**machine,'factory_id':fid});assert created.status_code==201,created.text
    item=created.json();assert item['location']==machine['location'] and item['factory_name']=='Main plant'
    assert client.get('/api/factories').json()['items'][0]['active_machine_count']==1
    assert client.post(f'/api/factories/{fid}/archive').status_code==409
    updated=client.put(f"/api/machines/{item['id']}",json={**machine,'name':'Updated'})
    assert updated.status_code==200 and updated.json()['factory_id']==fid
    assert client.post(f"/api/machines/{item['id']}/archive").status_code==200
    assert client.post(f'/api/factories/{fid}/archive').status_code==200
    assert client.post('/api/machines',json={**machine,'asset_code':'OTHER','factory_id':fid}).status_code==409
    assert client.post(f'/api/factories/{fid}/restore').status_code==200
    assert client.get(f"/api/machines/{item['id']}").json()['factory_name']=='Main plant'


@pytest.mark.parametrize('role,read_status,write_status',[('admin',200,201),('manager',200,403),('technician',403,403),('viewer',403,403)])
def test_factory_roles(client_and_users,role,read_status,write_status):
    client,tokens=client_and_users;auth(client,tokens[0]);switch_role(tokens[0],role)
    assert client.get('/api/factories').status_code==read_status
    assert client.post('/api/factories',json=data()).status_code==write_status


def test_factory_organization_isolation_and_machine_assignment(client_and_users,machine):
    client,tokens=client_and_users;auth(client,tokens[0])
    factory=client.post('/api/factories',json=data()).json()
    auth(client,tokens[1]);assert client.get('/api/factories').json()['total']==0
    assert client.put(f"/api/factories/{factory['id']}",json=data()).status_code==404
    assert client.post('/api/machines',json={**machine,'factory_id':factory['id']}).status_code==404
    assert client.post('/api/factories',json=data()).status_code==201
