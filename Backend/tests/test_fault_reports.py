"""Technician fault reports and manager breakdown conversion."""
from datetime import timedelta

import pytest
from main import now
from test_machines import auth, client_and_users, machine
from test_parts_requests import setup_request_context
from test_role_navigation import switch_role
from test_work_orders import set_session_role


def fault(order, **changes):
    return {'work_order_id':order['id'], 'title':'Motor overheating', 'description':'Unusual heat observed',
            'occurred_at':(now()-timedelta(minutes=10)).isoformat(), **changes}


def test_technician_report_review_and_single_breakdown_conversion(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,tech=setup_request_context(client,tokens,machine)
    response=client.post('/api/fault-reports',json=fault(order));assert response.status_code==201,response.text
    report=response.json();assert report['status']=='submitted' and report['machine_id']==order['machine_id']
    assert client.post(f"/api/fault-reports/{report['id']}/review").status_code==403
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    assert client.post(f"/api/fault-reports/{report['id']}/review").status_code==200
    converted=client.post(f"/api/fault-reports/{report['id']}/breakdown");assert converted.status_code==201,converted.text
    assert client.post(f"/api/fault-reports/{report['id']}/breakdown").status_code==409
    breakdown=client.get(f"/api/breakdowns/{converted.json()['breakdown_id']}").json()
    assert breakdown['machine_id']==order['machine_id'] and breakdown['work_order_id']==order['id'] and breakdown['status']=='open'
    assert client.get('/api/fault-reports').json()['items'][0]['status']=='converted'
    auth(client,tokens[1]);assert client.get('/api/fault-reports').json()['items'][0]['status']=='converted'


def test_fault_validation_cancel_and_order_history(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,_=setup_request_context(client,tokens,machine)
    assert client.post('/api/fault-reports',json=fault(order,title=' ')).status_code==422
    assert client.post('/api/fault-reports',json=fault(order,occurred_at=(now()+timedelta(days=1)).isoformat())).status_code==422
    assert client.post('/api/fault-reports',json=fault(order,occurred_at='2026-01-01T12:00:00')).status_code==422
    item=client.post('/api/fault-reports',json=fault(order)).json()
    assert client.post(f"/api/fault-reports/{item['id']}/cancel").status_code==200
    assert client.post(f"/api/fault-reports/{item['id']}/cancel").status_code==409
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    assert client.post(f"/api/fault-reports/{item['id']}/breakdown").status_code==409
    second=client.post('/api/machines',json={**machine,'asset_code':'OTHER-FAULT'}).json()['id']
    assert client.put(f"/api/work-orders/{order['id']}",json={'machine_id':second,'title':'Repair','order_type':'corrective'}).status_code==409


@pytest.mark.parametrize('role,status',[('admin',200),('manager',200),('technician',200),('viewer',403)])
def test_fault_report_roles(client_and_users,role,status):
    client,tokens=client_and_users;auth(client,tokens[0]);switch_role(tokens[0],role)
    assert client.get('/api/fault-reports').status_code==status
    assert client.get('/api/access/route',params={'path':'/dashboard/fault-reports'}).status_code==status


def test_fault_report_isolation(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,_=setup_request_context(client,tokens,machine)
    item=client.post('/api/fault-reports',json=fault(order)).json()
    set_session_role(tokens[1],'admin');client.cookies.clear();auth(client,tokens[1])
    assert client.get('/api/fault-reports').json()['total']==0
    assert client.post(f"/api/fault-reports/{item['id']}/review").status_code==404
