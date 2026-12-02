import { useEffect, useState, type FormEvent } from 'react'
import { CalendarClock, Plus } from 'lucide-react'
import { request, type MachinePage } from '../machines/api'
import { label } from '../workorders/api'
import { preventiveApi, type Schedule, type ScheduleInput, type SchedulePage } from './api'
import '../machines/machines.css'
import './preventive.css'

type Form = { machine: string; title: string; description: string; priority: string; interval: string; next_due: string; active: boolean }
const empty: Form = { machine: '', title: '', description: '', priority: 'medium', interval: '30', next_due: '', active: true }

function ScheduleForm({ editing, onClose, onSaved }: { editing: Schedule | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<Form>(() => editing ? { machine: String(editing.machine_id), title: editing.title, description: editing.description || '', priority: editing.priority, interval: String(editing.interval_days), next_due: editing.next_due, active: editing.active } : empty)
  const [machineSearch, setMachineSearch] = useState('')
  const [machinePage, setMachinePage] = useState(1)
  const [machines, setMachines] = useState<MachinePage | null>(null)
  const [machineError, setMachineError] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    setMachineError('')
    request<MachinePage>(`?page=${machinePage}&page_size=20&search=${encodeURIComponent(machineSearch)}`, { signal: controller.signal })
      .then(setMachines).catch(err => { if (!controller.signal.aborted) setMachineError(err.message) })
    return () => controller.abort()
  }, [machinePage, machineSearch])
  const set = (key: keyof Form, value: string | boolean) => setForm(old => ({ ...old, [key]: value }))
  const selectedIncluded = machines?.items.some(machine => String(machine.id) === form.machine)
  const [chosenLabel, setChosenLabel] = useState(editing ? `${editing.machine_name} (${editing.asset_code})` : '')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError('')
    if (!form.machine || !form.title.trim() || !form.next_due || !Number.isInteger(Number(form.interval)) || Number(form.interval) < 1 || Number(form.interval) > 3650) {
      setError('Choose a machine, enter a title and due date, and set an interval from 1 to 3650 days.'); return
    }
    const data: ScheduleInput = { machine_id: Number(form.machine), title: form.title.trim(), description: form.description.trim() || null, priority: form.priority, interval_days: Number(form.interval), next_due: form.next_due, active: form.active }
    setBusy(true)
    try { await preventiveApi(editing ? `/${editing.id}` : '', { method: editing ? 'PUT' : 'POST', body: JSON.stringify(data) }); onSaved() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to save schedule.') }
    finally { setBusy(false) }
  }
  return <section className="machine-panel preventive-form"><div className="machine-panel-heading"><div><h2>{editing ? 'Edit schedule' : 'New preventive schedule'}</h2><p>Choose an active machine and a recurring interval in days.</p></div></div><form onSubmit={submit} className="preventive-form-body"><div className="preventive-fields"><label className="machine-field"><span>Search machines</span><input value={machineSearch} onChange={e => { setMachineSearch(e.target.value); setMachinePage(1) }} placeholder="Name or asset code"/></label><label className="machine-field"><span>Machine *</span><select required value={form.machine} onChange={e => { set('machine', e.target.value); setChosenLabel(e.target.selectedOptions[0]?.text || '') }}><option value="">Select a machine</option>{form.machine && !selectedIncluded && <option value={form.machine}>{chosenLabel || 'Selected machine'}</option>}{machines?.items.map(machine => <option key={machine.id} value={machine.id}>{machine.name} ({machine.asset_code})</option>)}</select></label><div className="preventive-machine-pages"><button type="button" disabled={machinePage <= 1} onClick={() => setMachinePage(machinePage - 1)}>Previous machines</button><span>Page {machinePage} of {Math.max(1, Math.ceil((machines?.total || 0) / 20))}</span><button type="button" disabled={!machines || machinePage * 20 >= machines.total} onClick={() => setMachinePage(machinePage + 1)}>Next machines</button></div>{machineError && <p className="preventive-error" role="alert">{machineError}</p>}<label className="machine-field"><span>Schedule title *</span><input required maxLength={160} value={form.title} onChange={e => set('title', e.target.value)} placeholder="e.g. Inspect drive belt"/></label><label className="machine-field"><span>Priority</span><select value={form.priority} onChange={e => set('priority', e.target.value)}>{['low','medium','high','critical'].map(p => <option value={p} key={p}>{label(p)}</option>)}</select></label><label className="machine-field"><span>Repeat every (days) *</span><input type="number" min="1" max="3650" step="1" required value={form.interval} onChange={e => set('interval', e.target.value)}/></label><label className="machine-field"><span>Next due date *</span><input type="date" required value={form.next_due} onChange={e => set('next_due', e.target.value)}/></label><label className="machine-field preventive-wide"><span>Description</span><textarea maxLength={5000} value={form.description} onChange={e => set('description', e.target.value)}/></label><label className="preventive-wide preventive-checkbox"><input type="checkbox" checked={form.active} onChange={e => set('active', e.target.checked)}/> Schedule is active</label></div>{editing?.machine_archived && <p className="preventive-help">This machine is archived. Keep this schedule paused or choose an active machine.</p>}{error && <p className="preventive-error" role="alert">{error}</p>}<div className="machine-form-actions"><button className="machine-secondary" type="button" onClick={onClose}>Cancel</button><button className="machine-primary" disabled={busy}>{busy ? 'Saving...' : 'Save schedule'}</button></div></form></section>
}

export default function Preventive() {
  const [data, setData] = useState<SchedulePage | null>(null)
  const [search, setSearch] = useState('')
  const [state, setState] = useState('all')
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const [form, setForm] = useState<Schedule | 'new' | null>(null)
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [created, setCreated] = useState<{ work_order_id: number; work_order_number: string } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    preventiveApi<SchedulePage>(`?page=${page}&page_size=10&state=${state}&search=${encodeURIComponent(search)}`, { signal: controller.signal })
      .then(setData).catch(err => { if (!controller.signal.aborted) setError(err.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [search, state, page, revision])
  const reload = () => setRevision(n => n + 1)
  async function generate(item: Schedule) {
    if (!window.confirm(`Create an unassigned preventive work order for ${item.title} due ${item.next_due}?`)) return
    setBusyId(item.id); setError(''); setCreated(null)
    try { setCreated(await preventiveApi<{work_order_id:number;work_order_number:string}>(`/${item.id}/generate`, { method: 'POST' })); reload() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to create work order.') }
    finally { setBusyId(null) }
  }
  const pages = Math.max(1, Math.ceil((data?.total || 0) / 10))
  return <><div className="machine-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> PREVENTIVE MAINTENANCE</div><h1>Preventive maintenance</h1><p>Plan recurring work for your machines.</p></div>{!form && <button className="machine-primary" onClick={() => setForm('new')}><Plus size={17}/> New schedule</button>}</div><p className="preventive-help">Schedules repeat by a fixed number of days. When due, create a work order below; work orders are not created automatically. Due dates use UTC.</p>{form && <ScheduleForm key={form === 'new' ? 'new' : form.id} editing={form === 'new' ? null : form} onClose={() => setForm(null)} onSaved={() => { setForm(null); setPage(1); reload() }}/>}<section className="machine-panel"><div className="machine-panel-heading"><div><h2>Maintenance schedules</h2><p>Due and overdue schedules are ready for a work order.</p></div>{data && <span className="machine-count">{data.total} total</span>}</div><div className="machine-toolbar"><label className="machine-search"><span className="machine-sr">Search schedules</span><input value={search} onChange={e => { setSearch(e.target.value); setPage(1) }} placeholder="Search schedule or machine"/></label><label><span className="machine-sr">Schedule status</span><select value={state} onChange={e => { setState(e.target.value); setPage(1) }}><option value="all">All schedules</option><option value="due">Due or overdue</option><option value="upcoming">Upcoming</option><option value="paused">Paused</option></select></label></div>{created && <p className="preventive-success" role="status">Work order created: <a href={`/dashboard/maintenance/${created.work_order_id}`}>{created.work_order_number}</a>. It is unassigned; open it to assign a technician.</p>}{error && <p className="preventive-error" role="alert">{error}</p>}<div className="machine-table-wrap"><table className="machine-table"><thead><tr><th>Schedule</th><th>Machine</th><th>Frequency</th><th>Next due (UTC)</th><th>Status</th><th>Actions</th></tr></thead><tbody>{!loading && !error && data?.items.map(item => <tr key={item.id}><td><strong>{item.title}</strong><small className="work-number">{label(item.priority)} priority</small></td><td>{item.machine_name}<small className="work-number">{item.asset_code}{item.machine_archived ? ' · Archived' : ''}</small></td><td>Every {item.interval_days} days</td><td>{item.next_due}</td><td><span className="machine-badge">{!item.active ? 'Paused' : item.due ? 'Due' : 'Upcoming'}</span></td><td><div className="preventive-actions"><button type="button" onClick={() => setForm(item)}>Edit</button><button type="button" disabled={!item.due || item.machine_archived || busyId !== null} onClick={() => generate(item)}>{busyId === item.id ? 'Creating...' : 'Create work order'}</button></div></td></tr>)}</tbody></table></div>{loading ? <div className="machine-empty" role="status">Loading schedules...</div> : !error && data?.items.length === 0 ? <div className="machine-empty"><span><CalendarClock size={23}/></span><strong>No schedules found</strong><p>Create a schedule or change your filters.</p></div> : null}{data && data.total > 0 && <div className="machine-pagination"><span>Page {page} of {pages} · {data.total} total</span><div><button disabled={page <= 1 || loading} onClick={() => setPage(page - 1)}>Previous</button><button disabled={page >= pages || loading} onClick={() => setPage(page + 1)}>Next</button></div></div>}</section></>
}
