"""Current technician workload uses organization-scoped work orders."""
from datetime import timedelta

import pytest
from main import now
from test_machines import auth, client_and_users, machine
from test_parts_requests import setup_request_context
from test_role_navigation import switch_role


def test_workload_counts_active_assignments_only(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,tech=setup_request_context(client,tokens,machine)
    assert client.get('/api/team-workload').status_code==403
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    data={'machine_id':order['machine_id'],'title':'Overdue','order_type':'inspection','status':'assigned','assigned_user_id':tech['id'],'due_date':(now().date()-timedelta(days=1)).isoformat()}
    assert client.post('/api/work-orders',json=data).status_code==201
    assert client.post('/api/work-orders',json={**data,'title':'Finished','status':'completed'}).status_code==201
    result=client.get('/api/team-workload');assert result.status_code==200,result.text
    item=result.json()['items'][0]
    assert item['user_id']==tech['id'] and item['active_orders']==2 and item['overdue_orders']==1


@pytest.mark.parametrize('role,status',[('admin',200),('manager',200),('technician',403),('viewer',403)])
def test_workload_roles_and_empty_states(client_and_users,role,status):
    client,tokens=client_and_users;auth(client,tokens[0]);switch_role(tokens[0],role)
    response=client.get('/api/team-workload');assert response.status_code==status
    if status==200: assert response.json()['total']==0 and response.json()['items']==[]
