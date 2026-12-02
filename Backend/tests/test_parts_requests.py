"""Parts requests preserve organization scope and stock ledger integrity."""
from decimal import Decimal

import pytest
from test_machines import auth, client_and_users, machine
from test_role_navigation import switch_role
from test_work_orders import set_session_role


def setup_request_context(client, tokens, machine):
    auth(client, tokens[0]); org=client.get('/api/organizations/current').json()
    mid=client.post('/api/machines',json=machine).json()['id']
    part=client.post('/api/inventory',json={'code':'PART-1','name':'Bearing','unit':'pieces','reorder_level':'0'}).json()
    auth(client,tokens[1]); tech=client.get('/api/organizations/members').json()[0]
    auth(client,tokens[0]); assert client.post('/api/organizations/invitations',json={'email':tech['email'],'role':'technician'}).status_code==200
    auth(client,tokens[1]); invitation=client.get('/api/organizations/invitations').json()[0]
    assert client.post(f"/api/organizations/invitations/{invitation['id']}/accept").status_code==200
    auth(client,tokens[0]); order=client.post('/api/work-orders',json={'machine_id':mid,'title':'Repair','order_type':'corrective','status':'assigned','assigned_user_id':tech['id']}).json()
    auth(client,tokens[1]); set_session_role(tokens[1],'technician')
    assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    return org, part, order, tech


def test_issue_request_deducts_stock_once_and_records_history(client_and_users,machine):
    client,tokens=client_and_users
    assert client.get('/api/parts-requests').status_code == 401
    org,part,order,tech=setup_request_context(client,tokens,machine)
    assert client.get('/api/parts-requests/parts').json()['items'][0]['id']==part['id']
    data={'work_order_id':order['id'],'part_id':part['id'],'quantity':'2','notes':'Replace bearing'}
    response=client.post('/api/parts-requests',json=data); assert response.status_code==201,response.text
    item=response.json(); assert item['status']=='pending'
    assert client.post(f"/api/parts-requests/{item['id']}/issue").status_code==403
    auth(client,tokens[0]); assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    assert client.post(f"/api/parts-requests/{item['id']}/issue").status_code==409
    assert client.post(f"/api/inventory/{part['id']}/adjustments",json={'quantity_change':'5','reason':'Delivery'}).status_code==201
    issued=client.post(f"/api/parts-requests/{item['id']}/issue"); assert issued.status_code==200,issued.text
    assert client.post(f"/api/parts-requests/{item['id']}/issue").status_code==409
    assert Decimal(client.get(f"/api/inventory/{part['id']}").json()['quantity'])==3
    history=client.get(f"/api/inventory/{part['id']}/movements").json()
    assert history['total']==2 and Decimal(history['items'][0]['quantity_change'])==-2
    assert f"#{item['id']}" in history['items'][0]['reason']
    auth(client,tokens[1]); assert client.get('/api/parts-requests').json()['items'][0]['status']=='fulfilled'


def test_cancel_reject_and_no_stock_changes(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,_=setup_request_context(client,tokens,machine)
    data={'work_order_id':order['id'],'part_id':part['id'],'quantity':'1'}
    first=client.post('/api/parts-requests',json=data).json()
    assert client.post(f"/api/parts-requests/{first['id']}/cancel").status_code==200
    assert client.post(f"/api/parts-requests/{first['id']}/cancel").status_code==409
    second=client.post('/api/parts-requests',json=data).json()
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    assert client.post(f"/api/parts-requests/{second['id']}/reject").status_code==200
    assert client.post(f"/api/parts-requests/{second['id']}/issue").status_code==409
    assert client.get(f"/api/inventory/{part['id']}/movements").json()['total']==0


@pytest.mark.parametrize('role,status',[('admin',200),('manager',200),('technician',200),('viewer',403)])
def test_role_access(client_and_users,role,status):
    client,tokens=client_and_users;auth(client,tokens[0]);switch_role(tokens[0],role)
    assert client.get('/api/parts-requests').status_code==status
    assert client.get('/api/access/route',params={'path':'/dashboard/parts-requests'}).status_code==status


def test_issue_rechecks_assignment_and_archive(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,_=setup_request_context(client,tokens,machine)
    data={'work_order_id':order['id'],'part_id':part['id'],'quantity':'1'}
    assert client.post('/api/parts-requests',json={**data,'quantity':'0'}).status_code==422
    item=client.post('/api/parts-requests',json=data).json()
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    assert client.post(f"/api/inventory/{part['id']}/adjustments",json={'quantity_change':'2','reason':'Delivery'}).status_code==201
    assert client.post(f"/api/inventory/{part['id']}/archive").status_code==200
    assert client.post(f"/api/parts-requests/{item['id']}/issue").status_code==409
    assert client.post(f"/api/inventory/{part['id']}/restore").status_code==200
    order_update={'machine_id':order['machine_id'],'title':'Repair','order_type':'corrective','status':'open','assigned_user_id':None}
    assert client.put(f"/api/work-orders/{order['id']}",json=order_update).status_code==200
    assert client.post(f"/api/parts-requests/{item['id']}/issue").status_code==409
    assert Decimal(client.get(f"/api/inventory/{part['id']}").json()['quantity'])==2
    auth(client,tokens[1]); assert client.get('/api/parts-requests').json()['total']==0
