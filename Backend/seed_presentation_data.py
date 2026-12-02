"""Add clearly labelled presentation data to the local SmartMaint database only.
Existing accounts and records are never modified. Re-running skips records by sample identifiers.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.engine import make_url
from main import SessionLocal, settings
from organizations import Organization, Membership
from machines import Machine, MachineImage
from factories import Factory
from work_orders import WorkOrder
from preventive import PreventiveSchedule
from inventory import InventoryPart, StockMovement
from parts_requests import PartsRequest
from fault_reports import FaultReport
from breakdowns import Breakdown
from pathlib import Path

url = make_url(settings.database_url)
if url.host not in ('localhost', '127.0.0.1') or url.port != 5433 or url.database != 'smartmaint':
    raise SystemExit('Refusing to add sample data to a non-local database.')
today = date.today(); now = datetime.now(timezone.utc)
with SessionLocal() as db:
    for org in db.scalars(select(Organization)).all():
        admin = db.scalar(select(Membership).where(Membership.organization_id == org.id, Membership.role == 'admin', Membership.active.is_(True)).order_by(Membership.id))
        if not admin:
            print(f'Organization {org.id}: skipped (no active admin)'); continue
        techs = db.scalars(select(Membership).where(Membership.organization_id == org.id, Membership.role == 'technician', Membership.active.is_(True)).order_by(Membership.id)).all()
        factory = db.scalar(select(Factory).where(Factory.organization_id == org.id, Factory.code == 'DEMO-PRESENTATION'))
        if not factory:
            factory=Factory(organization_id=org.id,code='DEMO-PRESENTATION',name='Sample - Demonstration Factory',address='Sample data for presentation',archived=False);db.add(factory);db.flush()
        machines=[]
        for code,name,kind,img in [('DEMO-PRES-PUMP','Sample - Cooling Pump','Pump','pump.png'),('DEMO-PRES-MOTOR','Sample - Drive Motor','Motor','motor.png')]:
            machine=db.scalar(select(Machine).where(Machine.organization_id==org.id,Machine.asset_code==code))
            if not machine:
                machine=Machine(owner_id=admin.user_id,organization_id=org.id,factory_id=factory.id,name=name,asset_code=code,machine_type=kind,location='Sample factory - production area',operational_status='operational',description='Sample data for demonstration. Not a real machine.',archived=False);db.add(machine);db.flush()
                file=Path('sample_images')/img
                if file.exists(): db.add(MachineImage(machine_id=machine.id,content_type='image/png',data=file.read_bytes()))
            machines.append(machine)
        part=db.scalar(select(InventoryPart).where(InventoryPart.organization_id==org.id,InventoryPart.code=='DEMO-PRES-BEARING'))
        if not part:
            part=InventoryPart(organization_id=org.id,code='DEMO-PRES-BEARING',name='Sample - Bearing',unit='pieces',description='Sample data for demonstration.',quantity=Decimal('8'),reorder_level=Decimal('3'),archived=False);db.add(part);db.flush()
            db.add(StockMovement(organization_id=org.id,part_id=part.id,created_by_id=admin.user_id,quantity_change=Decimal('8'),balance_after=Decimal('8'),reason='Sample opening stock for demonstration'))
        if not db.scalar(select(PreventiveSchedule.id).where(PreventiveSchedule.organization_id==org.id,PreventiveSchedule.title=='Sample - Pump inspection schedule')):
            db.add(PreventiveSchedule(organization_id=org.id,machine_id=machines[0].id,title='Sample - Pump inspection schedule',description='Sample data; inspect pump and document observations.',priority='medium',interval_days=30,next_due=today,active=True))
        targets=techs or [None]
        for tech in targets:
            tid=tech.user_id if tech else None
            number=f'DEMO-{org.id}-{tid or 0}-01'
            order=db.scalar(select(WorkOrder).where(WorkOrder.number==number))
            if not order:
                order=WorkOrder(number=number,owner_id=admin.user_id,organization_id=org.id,machine_id=machines[0].id,assigned_user_id=tid,title='Sample - Inspect cooling pump',description='Demonstration only: inspect pump seals and record observations.',priority='high',order_type='inspection',status='assigned' if tid else 'open',due_date=today,checklist=[{'text':'Sample: inspect for leakage','completed':False},{'text':'Sample: check fasteners','completed':False}],technician_notes='Sample task for presentation.',labor_hours=Decimal('0'),repair_cost=Decimal('0'));db.add(order);db.flush()
                if tid:
                    db.add(PartsRequest(organization_id=org.id,requester_id=tid,work_order_id=order.id,part_id=part.id,quantity=Decimal('1'),notes='Sample request for presentation.',status='pending'))
                    db.add(FaultReport(organization_id=org.id,reporter_id=tid,work_order_id=order.id,machine_id=machines[0].id,title='Sample - Pump noise observation',description='Demonstration fault report; no actual sensor reading.',occurred_at=now,status='submitted'))
            number2=f'DEMO-{org.id}-{tid or 0}-02'
            if not db.scalar(select(WorkOrder.id).where(WorkOrder.number==number2)):
                db.add(WorkOrder(number=number2,owner_id=admin.user_id,organization_id=org.id,machine_id=machines[1].id,assigned_user_id=tid,title='Sample - Drive motor inspection completed',description='Sample completed maintenance task.',priority='medium',order_type='preventive',status='completed',due_date=today-timedelta(days=2),checklist=[{'text':'Sample: inspect motor housing','completed':True}],technician_notes='Sample: inspection recorded.',labor_hours=Decimal('1.50'),repair_cost=Decimal('0')))
        if not db.scalar(select(Breakdown.id).where(Breakdown.organization_id==org.id,Breakdown.title=='Sample - Motor stopped')):
            db.add(Breakdown(organization_id=org.id,machine_id=machines[1].id,created_by_id=admin.user_id,title='Sample - Motor stopped',description='Sample incident for demonstration only.',resolution='Sample: inspection completed.',started_at=now-timedelta(days=1,hours=2),ended_at=now-timedelta(days=1)))
        print(f'Organization {org.id}: sample records ready; {len(techs)} active technician(s)')
    db.commit()
print('Sample data committed.')
