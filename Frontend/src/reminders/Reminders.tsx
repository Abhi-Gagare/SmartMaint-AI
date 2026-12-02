import { useEffect, useState } from 'react'
import { Bell, RefreshCw } from 'lucide-react'
import { label } from '../workorders/api'
import { loadReminders, reminderLabel, type ReminderPage } from './api'
import './reminders.css'

export default function Reminders({ role }: { role: string }) {
  const [data, setData] = useState<ReminderPage | null>(null)
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    loadReminders(page, 10, controller.signal).then(result => {
      const lastPage = Math.max(1, Math.ceil(result.total / 10))
      if (page > lastPage) setPage(lastPage)
      else setData(result)
    }).catch(err => { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load reminders.') }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [page, revision])
  const pages = Math.max(1, Math.ceil((data?.total || 0) / 10))
  return <><div className="machine-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> WORK REMINDERS</div><h1>Work reminders</h1><p>{role === 'technician' ? 'Your active assigned work orders.' : 'Active work orders due today or overdue.'}</p></div><button type="button" className="machine-secondary" onClick={() => setRevision(n => n + 1)} disabled={loading}><RefreshCw size={16}/> Refresh</button></div><p className="reminders-note">This list is calculated from current work orders when opened or refreshed. Due dates use UTC. Completed and cancelled work is excluded; emails and push notifications are not sent.</p><section className="machine-panel"><div className="machine-panel-heading"><div><h2>Active reminders</h2><p>{role === 'technician' ? 'Only work assigned to you is shown.' : 'Work in your current organization is shown.'}</p></div>{data && !loading && !error && <span className="machine-count">{data.total} total</span>}</div>{loading ? <div className="machine-empty" role="status">Loading reminders...</div> : error ? <p className="reminders-error" role="alert">{error} <button type="button" onClick={() => setRevision(n => n + 1)}>Try again</button></p> : !data?.items.length ? <div className="machine-empty"><span><Bell size={23}/></span><strong>No work reminders</strong><p>There is no matching active work right now.</p></div> : <ul className="reminders-list">{data.items.map(item => <li key={item.work_order_id}><div><span className={`reminders-tag ${item.kind}`}>{reminderLabel(item.kind)}</span><h3><a href={`/dashboard/maintenance/${item.work_order_id}`}>{item.title}</a></h3><p>{item.number} · {item.machine_name} ({item.asset_code})</p><p>{item.due_date ? `Due ${item.due_date} (UTC)` : 'No due date'} · {label(item.status)} · {label(item.priority)} priority</p></div><a className="machine-table-link" href={`/dashboard/maintenance/${item.work_order_id}`}>View work order</a></li>)}</ul>}{data && data.total > 0 && !error && <div className="machine-pagination"><span>Page {page} of {pages} · {data.total} total</span><div><button type="button" disabled={page <= 1 || loading} onClick={() => setPage(page - 1)}>Previous</button><button type="button" disabled={page >= pages || loading} onClick={() => setPage(page + 1)}>Next</button></div></div>}</section></>
}

export function ReminderSummary() {
  const [data, setData] = useState<ReminderPage | null>(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    loadReminders(1, 3, controller.signal).then(setData).catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [])
  return <section className="dash-panel dash-alerts"><div className="dash-panel-head"><div><h2>Work reminders</h2><p>Current maintenance work needing attention</p></div><Bell size={18}/></div>{error ? <p className="reminders-summary-state" role="alert">Unable to load work reminders.</p> : !data ? <p className="reminders-summary-state" role="status">Loading reminders...</p> : !data.items.length ? <p className="reminders-summary-state">No work reminders right now.</p> : <ul className="reminders-summary">{data.items.map(item => <li key={item.work_order_id}><a href={`/dashboard/maintenance/${item.work_order_id}`}><span>{reminderLabel(item.kind)}</span><strong>{item.title}</strong></a></li>)}</ul>}<a className="dash-panel-link" href="/dashboard/notifications">View work reminders</a></section>
}
