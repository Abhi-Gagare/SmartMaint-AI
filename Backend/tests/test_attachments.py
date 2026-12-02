"""Attachment access, limits, validation and retained removal."""
from io import BytesIO

from PIL import Image

from test_machines import auth, client_and_users, machine
from test_parts_requests import setup_request_context
from test_role_navigation import switch_role


def png():
    output=BytesIO(); Image.new('RGB',(2,2),'white').save(output,format='PNG'); return output.getvalue()


def upload(client,order_id,content=None,filename='inspection.png',content_type='image/png'):
    return client.post(f'/api/work-orders/{order_id}/attachments', params={'filename':filename},
                       content=content if content is not None else png(), headers={'Content-Type':content_type})


def test_private_upload_download_and_viewer_access(client_and_users,machine):
    client,tokens=client_and_users;auth(client,tokens[0])
    mid=client.post('/api/machines',json=machine).json()['id']
    order=client.post('/api/work-orders',json={'machine_id':mid,'title':'Inspect','order_type':'inspection'}).json()
    result=upload(client,order['id']);assert result.status_code==201,result.text
    item=result.json(); assert item['size']==len(png())
    listed=client.get(f"/api/work-orders/{order['id']}/attachments").json()['items'];assert len(listed)==1 and listed[0]['filename']=='inspection.png'
    download=client.get(f"/api/work-orders/{order['id']}/attachments/{item['id']}")
    assert download.status_code==200 and download.content==png()
    assert download.headers['content-type']=='application/octet-stream' and 'attachment' in download.headers['content-disposition']
    switch_role(tokens[0],'viewer')
    assert client.get(f"/api/work-orders/{order['id']}/attachments/{item['id']}").status_code==200
    assert upload(client,order['id']).status_code==403
    assert client.delete(f"/api/work-orders/{order['id']}/attachments/{item['id']}").status_code==403
    switch_role(tokens[0],'admin')
    assert client.delete(f"/api/work-orders/{order['id']}/attachments/{item['id']}").status_code==200
    assert client.get(f"/api/work-orders/{order['id']}/attachments/{item['id']}").status_code==404
    assert client.get(f"/api/work-orders/{order['id']}/attachments").json()['items']==[]
    auth(client,tokens[1])
    assert client.get(f"/api/work-orders/{order['id']}/attachments").status_code==404


def test_technician_can_upload_and_only_remove_own_files(client_and_users,machine):
    client,tokens=client_and_users;org,part,order,tech=setup_request_context(client,tokens,machine)
    own=upload(client,order['id']);assert own.status_code==201,own.text
    auth(client,tokens[0]);assert client.post(f"/api/organizations/{org['id']}/select").status_code==200
    admin_file=upload(client,order['id'],filename='admin.png').json()
    auth(client,tokens[1])
    assert client.delete(f"/api/work-orders/{order['id']}/attachments/{admin_file['id']}").status_code==403
    assert client.delete(f"/api/work-orders/{order['id']}/attachments/{own.json()['id']}").status_code==200


def test_attachment_types_sizes_and_count(client_and_users,machine,monkeypatch):
    import attachments
    client,tokens=client_and_users;auth(client,tokens[0])
    mid=client.post('/api/machines',json=machine).json()['id']
    order=client.post('/api/work-orders',json={'machine_id':mid,'title':'Inspect','order_type':'inspection'}).json()
    assert upload(client,order['id'],content=b'not an image').status_code==415
    assert upload(client,order['id'],filename='bad.exe').status_code==415
    assert upload(client,order['id'],filename='../unsafe.png').status_code==422
    monkeypatch.setattr(attachments,'MAX_BYTES',100)
    assert upload(client,order['id'],content=b'X'*101).status_code==413
    monkeypatch.setattr(attachments,'MAX_FILES',1)
    assert upload(client,order['id']).status_code==201
    assert upload(client,order['id']).status_code==409
