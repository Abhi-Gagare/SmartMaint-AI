import { useEffect, useState, type FormEvent } from 'react'
import { Plus, Wrench } from 'lucide-react'
import { request, type MachinePage } from '../machines/api'
import { api, type WorkPage } from '../workorders/api'
import { breakdownApi, type Breakdown, type BreakdownInput, type BreakdownPage } from './api'
import '../machines/machines.css'
import '../preventive/preventive.css'
import './breakdowns.css'

type Form = { machine: string; order: string; title: string; description: string; resolution: string; started: string; ended: string }
const blank: Form = { machine: '', order: '', title: '', description: '', resolution: '', started: '', ended: '' }
const pad = (n: number) => String(n).padStart(2, '0')
function localInput(value: string | null) {
  if (!value) return ''
  const d = new Date(value)
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}
function displayTime(value: string | null) { return value ? new Date(value).toLocaleString() : 'Ongoing' }

function BreakdownForm({ item, onClose, onSaved }: { item: Breakdown | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<Form>(() => item ? { machine: String(item.machine_id), order: item.work_order_id ? String(item.work_order_id) : '', title: item.title, description: item.description, resolution: item.resolution || '', started: localInput(item.started_at), ended: localInput(item.ended_at) } : blank)
  const [machineSearch, setMachineSearch] = useState(''), [machinePage, setMachinePage] = useState(1)
  const [machines, setMachines] = useState<MachinePage | null>(null), [machineLabel, setMachineLabel] = useState(item ? `${item.machine_name} (${item.asset_code})` : '')
  const [orderSearch, setOrderSearch] = useState(''), [orderPage, setOrderPage] = useState(1)
  const [orders, setOrders] = useState<WorkPage | null>(null), [orderLabel, setOrderLabel] = useState(item?.work_order_number || '')
  const [machineError, setMachineError] = useState(''), [orderError, setOrderError] = useState('')
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController(); setMachineError('')
    request<MachinePage>(`?page=${machinePage}&page_size=20&search=${encodeURIComponent(machineSearch)}`, { signal: controller.signal }).then(setMachines).catch(err => { if (!controller.signal.aborted) setMachineError(err.message) })
    return () => controller.abort()
  }, [machineSearch, machinePage])
  useEffect(() => {
    if (!form.machine) { setOrders(null); return }
    const controller = new AbortController(); setOrderError(''); setOrders(null)
    api<WorkPage>(`?machine_id=${form.machine}&page=${orderPage}&page_size=20&search=${encodeURIComponent(orderSearch)}`, { signal: controller.signal }).then(setOrders).catch(err => { if (!controller.signal.aborted) setOrderError(err.message) })
    return () => controller.abort()
  }, [form.machine, orderPage, orderSearch])
  const set = (key: keyof Form, value: string) => setForm(old => ({ ...old, [key]: value }))
  const machineIncluded = machines?.items.some(machine => String(machine.id) === form.machine)
  const orderIncluded = orders?.items.some(order => String(order.id) === form.order)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError('')
    const start = new Date(form.started), end = form.ended ? new Date(form.ended) : null
    if (!form.machine || !form.title.trim() || !form.description.trim() || !form.started || Number.isNaN(start.getTime()) || (end && Number.isNaN(end.getTime()))) { setError('Select a machine and enter the title, problem description and start time.'); return }
    if ((end && end < start) || start.getTime() > Date.now() || (end && end.getTime() > Date.now())) { setError('End time must be after start time, and both times must not be in the future.'); return }
    const payload: BreakdownInput = { machine_id: Number(form.machine), work_order_id: form.order ? Number(form.order) : null, title: form.title.trim(), description: form.description.trim(), resolution: form.resolution.trim() || null, started_at: start.toISOString(), ended_at: end ? end.toISOString() : null }
    setBusy(true)
    try { await breakdownApi(item ? `/${item.id}` : '', { method: item ? 'PUT' : 'POST', body: JSON.stringify(payload) }); onSaved() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to save breakdown.') }
    finally { setBusy(false) }
  }
  return <section className="machine-panel preventive-form"><div className="machine-panel-heading"><div><h2>{item ? 'Edit breakdown' : 'Record breakdown'}</h2><p>Times use your device’s local time. The end time is optional until work is complete.</p></div></div><form className="preventive-form-body" onSubmit={submit}><div className="preventive-fields"><label className="machine-field"><span>Search machines</span><input value={machineSearch} onChange={e => { setMachineSearch(e.target.value); setMachinePage(1) }} placeholder="Name or asset code"/></label><label className="machine-field"><span>Machine *</span><select required value={form.machine} onChange={e => { const id = e.target.value; setMachineLabel(e.target.selectedOptions[0]?.text || ''); setForm(old => ({ ...old, machine: id, order: '' })); setOrderLabel(''); setOrderPage(1); setOrderSearch('') }}><option value="">Select a machine</option>{form.machine && !machineIncluded && <option value={form.machine}>{machineLabel}</option>}{machines?.items.map(machine => <option key={machine.id} value={machine.id}>{machine.name} ({machine.asset_code})</option>)}</select></label><div className="preventive-machine-pages"><button type="button" disabled={machinePage <= 1} onClick={() => setMachinePage(machinePage-1)}>Previous machines</button><span>Page {machinePage} of {Math.max(1, Math.ceil((machines?.total || 0)/20))}</span><button type="button" disabled={!machines || machinePage*20 >= machines.total} onClick={() => setMachinePage(machinePage+1)}>Next machines</button></div>{machineError && <p className="preventive-error" role="alert">{machineError}</p>}<label className="machine-field"><span>Search work orders</span><input disabled={!form.machine} value={orderSearch} onChange={e => { setOrderSearch(e.target.value); setOrderPage(1) }} placeholder="Title or order number"/></label><label className="machine-field"><span>Linked work order (optional)</span><select disabled={!form.machine} value={form.order} onChange={e => { set('order', e.target.value); setOrderLabel(e.target.selectedOptions[0]?.text || '') }}><option value="">No linked work order</option>{form.order && !orderIncluded && <option value={form.order}>{orderLabel}</option>}{orders?.items.map(order => <option key={order.id} value={order.id}>{order.number} · {order.title}</option>)}</select></label><div className="preventive-machine-pages"><button type="button" disabled={orderPage <= 1} onClick={() => setOrderPage(orderPage-1)}>Previous orders</button><span>Page {orderPage} of {Math.max(1, Math.ceil((orders?.total || 0)/20))}</span><button type="button" disabled={!orders || orderPage*20 >= orders.total} onClick={() => setOrderPage(orderPage+1)}>Next orders</button></div>{orderError && <p className="preventive-error" role="alert">{orderError}</p>}<label className="machine-field preventive-wide"><span>Breakdown title *</span><input required maxLength={160} value={form.title} onChange={e => set('title', e.target.value)} placeholder="e.g. Motor stopped unexpectedly"/></label><label className="machine-field"><span>Start time (local) *</span><input type="datetime-local" step="1" required value={form.started} onChange={e => set('started', e.target.value)}/></label><label className="machine-field"><span>End time (local, optional)</span><input type="datetime-local" step="1" value={form.ended} onChange={e => set('ended', e.target.value)}/></label><label className="machine-field preventive-wide"><span>Problem description *</span><textarea required maxLength={5000} value={form.description} onChange={e => set('description', e.target.value)}/></label><label className="machine-field preventive-wide"><span>Resolution / repair notes</span><textarea maxLength={5000} value={form.resolution} onChange={e => set('resolution', e.target.value)}/></label></div>{item?.machine_archived && <p className="preventive-help">The linked machine is archived. Existing history can be edited, but new breakdowns require an active machine.</p>}{error && <p className="preventive-error" role="alert">{error}</p>}<div className="machine-form-actions"><button className="machine-secondary" type="button" onClick={onClose}>Cancel</button><button className="machine-primary" disabled={busy}>{busy ? 'Saving...' : 'Save breakdown'}</button></div></form></section>
}

export default function Breakdowns({ role }: { role: string }) {
  const canEdit = role === 'admin' || role === 'manager'
  const [data, setData] = useState<BreakdownPage | null>(null), [search, setSearch] = useState(''), [state, setState] = useState('all'), [page, setPage] = useState(1), [revision, setRevision] = useState(0)
  const [form, setForm] = useState<Breakdown | 'new' | null>(null), [expanded, setExpanded] = useState<number | null>(null)
  const [loading, setLoading] = useState(true), [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError('')
    breakdownApi<BreakdownPage>(`?page=${page}&page_size=10&state=${state}&search=${encodeURIComponent(search)}`, { signal: controller.signal }).then(result => { const last = Math.max(1, Math.ceil(result.total/10)); if (page > last) setPage(last); else setData(result) }).catch(err => { if (!controller.signal.aborted) setError(err.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [search, state, page, revision])
  const pages = Math.max(1, Math.ceil((data?.total || 0)/10))
  return <><div className="machine-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> BREAKDOWNS</div><h1>{canEdit ? 'Breakdowns & downtime' : 'Breakdown history'}</h1><p>Review recorded machine breakdowns and repair history.</p></div>{canEdit && !form && <button className="machine-primary" onClick={() => setForm('new')}><Plus size={17}/> Record breakdown</button>}</div><p className="preventive-help">Downtime is calculated from the recorded start and end times. Ongoing breakdowns have no final duration. Times are shown in your device’s local time.</p>{form && canEdit && <BreakdownForm key={form === 'new' ? 'new' : form.id} item={form === 'new' ? null : form} onClose={() => setForm(null)} onSaved={() => { setForm(null); setPage(1); setRevision(n => n+1) }}/>}<section className="machine-panel"><div className="machine-panel-heading"><div><h2>Breakdown records</h2><p>Search by title, machine name or asset code.</p></div>{data && !loading && <span className="machine-count">{data.total} total</span>}</div><div className="machine-toolbar"><label className="machine-search"><span className="machine-sr">Search breakdowns</span><input value={search} onChange={e => { setSearch(e.target.value); setPage(1) }} placeholder="Search breakdowns or machines"/></label><label><span className="machine-sr">Breakdown status</span><select value={state} onChange={e => { setState(e.target.value); setPage(1) }}><option value="all">All statuses</option><option value="open">Open</option><option value="resolved">Resolved</option></select></label></div>{error && <p className="preventive-error" role="alert">{error}</p>}{loading ? <div className="machine-empty" role="status">Loading breakdowns...</div> : !error && !data?.items.length ? <div className="machine-empty"><span><Wrench size={23}/></span><strong>No breakdowns found</strong><p>Records will appear here when added.</p></div> : !error && <ul className="breakdown-list">{data?.items.map(item => <li key={item.id}><div className="breakdown-row"><div><span className={`breakdown-status ${item.status}`}>{item.status === 'open' ? 'Open' : 'Resolved'}</span><h3>{item.title}</h3><p>{item.machine_name} · {item.asset_code}{item.machine_archived ? ' · Archived' : ''}</p><p>Started: {displayTime(item.started_at)} · {item.downtime_minutes === null ? 'Ongoing' : `${item.downtime_minutes} minutes downtime`}</p></div><div className="breakdown-actions"><button type="button" aria-expanded={expanded === item.id} aria-controls={`breakdown-${item.id}`} onClick={() => setExpanded(expanded === item.id ? null : item.id)}>{expanded === item.id ? 'Hide details' : 'View details'}</button>{canEdit && <button type="button" onClick={() => setForm(item)}>Edit</button>}</div></div>{expanded === item.id && <div id={`breakdown-${item.id}`} className="breakdown-details"><p><strong>Problem:</strong> {item.description}</p><p><strong>End time:</strong> {displayTime(item.ended_at)}</p><p><strong>Resolution:</strong> {item.resolution || 'Not provided'}</p><p><strong>Linked work order:</strong> {item.work_order_id ? <a href={`/dashboard/maintenance/${item.work_order_id}`}>{item.work_order_number}</a> : 'None'}</p></div>}</li>)}</ul>}{data && data.total > 0 && !error && <div className="machine-pagination"><span>Page {page} of {pages} · {data.total} total</span><div><button disabled={page <= 1 || loading} onClick={() => setPage(page-1)}>Previous</button><button disabled={page >= pages || loading} onClick={() => setPage(page+1)}>Next</button></div></div>}</section></>
}
