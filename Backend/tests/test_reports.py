"""Operational reports use real organization records in rolled-back transactions."""
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from main import app, db_session, now
from test_machines import auth, client_and_users, machine
from test_role_navigation import switch_role
from work_orders import WorkOrder


def period():
    today = now().date()
    return {'start': (today - timedelta(days=2)).isoformat(), 'end': today.isoformat()}


def test_report_aggregates_recorded_work_and_breakdowns(client_and_users, machine):
    client, tokens = client_and_users
    assert client.get('/api/reports/maintenance', params=period()).status_code == 401
    auth(client, tokens[0]); mid = client.post('/api/machines', json=machine).json()['id']
    overdue = client.post('/api/work-orders', json={'machine_id': mid, 'title': 'Overdue', 'order_type': 'corrective', 'priority': 'high', 'due_date': (now().date() - timedelta(days=1)).isoformat(), 'labor_hours': '1.25', 'repair_cost': '50.25'}).json()
    complete = client.post('/api/work-orders', json={'machine_id': mid, 'title': 'Complete', 'order_type': 'inspection', 'priority': 'low', 'status': 'completed', 'labor_hours': '2.50', 'repair_cost': '20.00'}).json()
    old = client.post('/api/work-orders', json={'machine_id': mid, 'title': 'Old', 'order_type': 'inspection', 'repair_cost': '999.00'}).json()
    generator = app.dependency_overrides[db_session](); db = next(generator)
    db.scalar(select(WorkOrder).where(WorkOrder.id == old['id'])).created_at = now() - timedelta(days=10)
    db.commit(); generator.close()
    start = now() - timedelta(hours=3)
    assert client.post('/api/breakdowns', json={'machine_id':mid,'title':'Resolved','description':'Stopped','started_at':start.isoformat(),'ended_at':(start+timedelta(minutes=90)).isoformat()}).status_code == 201
    assert client.post('/api/breakdowns', json={'machine_id':mid,'title':'Open','description':'Stopped','started_at':start.isoformat()}).status_code == 201
    response = client.get('/api/reports/maintenance', params=period())
    assert response.status_code == 200, response.text
    report = response.json(); work = report['work_orders']; breakdown = report['breakdowns']
    assert work['total'] == 2 and work['overdue'] == 1
    assert work['statuses']['open'] == 1 and work['statuses']['completed'] == 1
    assert work['priorities']['high'] == 1 and work['priorities']['low'] == 1
    assert Decimal(work['labor_hours']) == Decimal('3.75') and Decimal(work['repair_cost']) == Decimal('70.25')
    assert breakdown['total'] == 2 and breakdown['open'] == 1 and breakdown['resolved'] == 1
    assert Decimal(breakdown['closed_downtime_minutes']) == Decimal('90')
    assert report['work_by_machine'][0]['id'] == mid and report['work_by_machine'][0]['count'] == 2
    assert report['breakdowns_by_machine'][0]['count'] == 2
    assert Decimal(report['breakdowns_by_machine'][0]['closed_downtime_minutes']) == Decimal('90')
    assert overdue['id'] != complete['id']


@pytest.mark.parametrize('role,status',[('admin',200),('manager',200),('viewer',200),('technician',403)])
def test_report_role_permissions(client_and_users, role, status):
    client, tokens = client_and_users; auth(client, tokens[0]); switch_role(tokens[0], role)
    assert client.get('/api/reports/maintenance', params=period()).status_code == status
    assert client.get('/api/access/route', params={'path':'/dashboard/reports'}).status_code == status


def test_report_isolation_empty_and_date_validation(client_and_users, machine):
    client, tokens = client_and_users; auth(client, tokens[0])
    mid = client.post('/api/machines', json=machine).json()['id']
    client.post('/api/work-orders', json={'machine_id':mid,'title':'Private','order_type':'inspection','repair_cost':'99.00'})
    client.post('/api/breakdowns', json={'machine_id':mid,'title':'Private','description':'Stopped','started_at':now().isoformat()})
    auth(client, tokens[1])
    result = client.get('/api/reports/maintenance', params=period()).json()
    assert result['work_orders']['total'] == result['breakdowns']['total'] == 0
    assert result['work_by_machine'] == result['breakdowns_by_machine'] == []
    assert client.get('/api/reports/maintenance', params={'start':'2026-02-01','end':'2026-01-01'}).status_code == 422
    assert client.get('/api/reports/maintenance', params={'start':'2025-01-01','end':'2026-01-02'}).status_code == 422
    assert client.get('/api/reports/maintenance', params={'start':'9999-12-31','end':'9999-12-31'}).status_code == 422
    assert client.get('/api/reports/maintenance', params={'start':'bad','end':'2026-01-01'}).status_code == 422


def test_top_machine_limit_is_labeled(client_and_users, machine, monkeypatch):
    import reports
    client, tokens = client_and_users; auth(client, tokens[0])
    first = client.post('/api/machines', json=machine).json()['id']
    second = client.post('/api/machines', json={**machine,'asset_code':'OTHER-REPORT'}).json()['id']
    for mid in (first, second):
        assert client.post('/api/work-orders', json={'machine_id':mid,'title':'Check','order_type':'inspection'}).status_code == 201
    monkeypatch.setattr(reports, 'MAX_MACHINES', 1)
    result = client.get('/api/reports/maintenance', params=period())
    assert result.status_code == 200
    assert len(result.json()['work_by_machine']) == 1 and result.json()['work_by_machine_truncated'] is True
