"""Work-resource indexes use the same role and organization boundaries as orders."""
import pytest
from test_attachments import upload
from test_machines import auth, client_and_users, machine
from test_parts_requests import setup_request_context
from test_role_navigation import switch_role


def test_indexes_reuse_assigned_order_checklist_notes_and_attachments(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,tech=setup_request_context(client,tokens,machine)
    assert client.get('/api/work-resources/checklists').json()['total']==0
    own=upload(client,order['id']);assert own.status_code==201,own.text
    assert client.get('/api/work-resources/notes').json()['items'][0]['attachment_count']==1
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    data={'machine_id':order['machine_id'],'assigned_user_id':tech['id'],'title':'Repair','order_type':'corrective','status':'assigned',
          'checklist':[{'text':'Inspect bearing','completed':True}],'technician_notes':'Checked alignment'}
    assert client.put(f"/api/work-orders/{order['id']}",json=data).status_code==200
    auth(client,tokens[1])
    checklist=client.get('/api/work-resources/checklists').json()
    notes=client.get('/api/work-resources/notes').json()
    assert checklist['total']==1 and checklist['items'][0]['checklist'][0]['completed'] is True
    assert notes['total']==1 and notes['items'][0]['notes']=='Checked alignment'
    auth(client,tokens[0])
    data['assigned_user_id']=None;data['status']='open'
    assert client.put(f"/api/work-orders/{order['id']}",json=data).status_code==200
    auth(client,tokens[1]);assert client.get('/api/work-resources/checklists').json()['total']==0


@pytest.mark.parametrize('role,status',[('admin',200),('manager',403),('technician',200),('viewer',403)])
def test_work_resource_roles(client_and_users,role,status):
    client,tokens=client_and_users;auth(client,tokens[0]);switch_role(tokens[0],role)
    assert client.get('/api/work-resources/checklists').status_code==status
    assert client.get('/api/work-resources/notes').status_code==status
    assert client.get('/api/access/route',params={'path':'/dashboard/checklists'}).status_code==status
