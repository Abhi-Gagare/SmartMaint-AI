import { useEffect, useState, type FormEvent } from 'react'
import { Activity, ClipboardList, Clock3, Wrench } from 'lucide-react'
import { label } from '../workorders/api'
import './reports.css'

type MachineCount = { id: number; name: string; asset_code: string; archived: boolean; count: number }
type BreakdownMachine = MachineCount & { closed_downtime_minutes: string }
type Report = {
  start: string; end: string; as_of: string
  work_orders: { total: number; overdue: number; labor_hours: string; repair_cost: string; statuses: Record<string, number>; priorities: Record<string, number> }
  breakdowns: { total: number; open: number; resolved: number; closed_downtime_minutes: string }
  work_by_machine: MachineCount[]; work_by_machine_truncated: boolean
  breakdowns_by_machine: BreakdownMachine[]; breakdowns_by_machine_truncated: boolean
}
const utcDate = (date: Date) => date.toISOString().slice(0, 10)
function initialRange() { const end = new Date(); const start = new Date(end.getTime() - 29 * 86400000); return { start: utcDate(start), end: utcDate(end) } }

function Distribution({ title, counts, total }: { title: string; counts: Record<string, number>; total: number }) {
  return <section className="dash-panel report-panel"><div className="report-panel-head"><h2>{title}</h2><p>Current values for work orders created in the selected period.</p></div>{total === 0 ? <p className="report-empty">No work orders in this period.</p> : <ul className="report-bars">{Object.entries(counts).map(([name, value]) => <li key={name}><div><span>{label(name)}</span><strong>{value}</strong></div><div className="report-bar-track" aria-hidden="true"><span style={{width:`${(value / total) * 100}%`}}/></div></li>)}</ul>}</section>
}

function MachineTable({ title, items, truncated, breakdown }: { title: string; items: (MachineCount | BreakdownMachine)[]; truncated: boolean; breakdown?: boolean }) {
  return <section className="dash-panel report-panel"><div className="report-panel-head"><h2>{title}</h2><p>Ordered by record count. Showing up to 10 machines.</p></div>{items.length ? <div className="report-table-wrap"><table className="report-table"><thead><tr><th>Machine</th><th>Records</th>{breakdown && <th>Closed downtime (min)</th>}</tr></thead><tbody>{items.map(item => <tr key={item.id}><td><a href={`/dashboard/machines/${item.id}`}>{item.name}</a><small>{item.asset_code}{item.archived ? ' · Archived' : ''}</small></td><td>{item.count}</td>{breakdown && <td>{'closed_downtime_minutes' in item ? item.closed_downtime_minutes : '—'}</td>}</tr>)}</tbody></table></div> : <p className="report-empty">No matching machine records in this period.</p>}{truncated && <p className="report-footnote">More machines have records; this table shows the top 10.</p>}</section>
}

export default function Reports() {
  const [draft, setDraft] = useState(initialRange)
  const [range, setRange] = useState(initialRange)
  const [report, setReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError(''); setReport(null)
    async function load() {
      try {
        const response = await fetch(`/api/reports/maintenance?start=${range.start}&end=${range.end}`, { credentials:'same-origin', signal:controller.signal })
        if (response.status === 401) { window.location.assign('/login'); return }
        const data = await response.json().catch(() => null)
        if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Unable to load the report.')
        if (!data?.work_orders || !data?.breakdowns || !Array.isArray(data.work_by_machine) || !Array.isArray(data.breakdowns_by_machine)) throw new Error('The report returned an unexpected response.')
        setReport(data as Report)
      } catch (err) { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load the report.') }
      finally { if (!controller.signal.aborted) setLoading(false) }
    }
    void load(); return () => controller.abort()
  }, [range.start, range.end, revision])
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setFormError('')
    const start = Date.parse(`${draft.start}T00:00:00Z`), end = Date.parse(`${draft.end}T00:00:00Z`)
    if (!draft.start || !draft.end || !Number.isFinite(start) || !Number.isFinite(end) || end < start || (end-start)/86400000 > 365) { setFormError('Choose a valid date range of at most 366 days.'); return }
    if (draft.start === range.start && draft.end === range.end) setRevision(n => n + 1)
    else setRange(draft)
  }
  return <><div className="report-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> REPORTS</div><h1>Maintenance reports</h1><p>Review work orders and recorded breakdowns for your organization.</p></div><span>Read-only</span></div><form className="dash-panel report-filter" onSubmit={submit}><label>Start date (UTC)<input type="date" required value={draft.start} onChange={e => setDraft(old => ({...old,start:e.target.value}))}/></label><label>End date (UTC)<input type="date" required value={draft.end} onChange={e => setDraft(old => ({...old,end:e.target.value}))}/></label><button type="submit" disabled={loading}>{loading ? 'Loading...' : 'Show report'}</button>{formError && <p className="report-error" role="alert">{formError}</p>}</form><p className="report-note">Work orders are selected by their creation date; breakdowns by their start date. Counts and statuses reflect the current records, not a historical snapshot. Dates use UTC.</p>{loading ? <div className="machine-empty" role="status">Loading report...</div> : error ? <div className="report-error" role="alert">{error} <button type="button" onClick={() => setRevision(n => n+1)}>Try again</button></div> : report && <><div className="report-scope">Reporting period: {report.start} to {report.end} · Current status as of {report.as_of} UTC</div><div className="report-metrics"><article><ClipboardList size={19}/><span>Work orders created</span><strong>{report.work_orders.total}</strong></article><article><Activity size={19}/><span>Currently completed</span><strong>{report.work_orders.statuses.completed}</strong></article><article><Clock3 size={19}/><span>Currently overdue</span><strong>{report.work_orders.overdue}</strong></article><article><Wrench size={19}/><span>Breakdowns started</span><strong>{report.breakdowns.total}</strong></article></div><div className="report-grid"><Distribution title="Work orders by status" counts={report.work_orders.statuses} total={report.work_orders.total}/><Distribution title="Work orders by priority" counts={report.work_orders.priorities} total={report.work_orders.total}/><section className="dash-panel report-panel"><div className="report-panel-head"><h2>Recorded work and costs</h2><p>Current values on work orders created in this period.</p></div>{report.work_orders.total === 0 ? <p className="report-empty">No work orders in this period.</p> : <dl className="report-totals"><div><dt>Labor hours</dt><dd>{report.work_orders.labor_hours}</dd></div><div><dt>Repair cost amount</dt><dd>{report.work_orders.repair_cost}</dd></div></dl>}<p className="report-footnote">Currency is not configured. Unentered amounts are stored as zero; repair cost does not include calculated labor cost.</p></section><section className="dash-panel report-panel"><div className="report-panel-head"><h2>Breakdown summary</h2><p>Breakdowns that started in this period.</p></div>{report.breakdowns.total === 0 ? <p className="report-empty">No breakdowns started in this period.</p> : <dl className="report-totals"><div><dt>Open now</dt><dd>{report.breakdowns.open}</dd></div><div><dt>Resolved now</dt><dd>{report.breakdowns.resolved}</dd></div><div><dt>Recorded closed downtime (minutes)</dt><dd>{report.breakdowns.resolved ? report.breakdowns.closed_downtime_minutes : '—'}</dd></div></dl>}<p className="report-footnote">Downtime uses full recorded duration of resolved events, even if it extends beyond this period. Overlapping events may be counted more than once; ongoing events are excluded.</p></section><MachineTable title="Work orders by machine" items={report.work_by_machine} truncated={report.work_by_machine_truncated}/><MachineTable title="Breakdowns by machine" items={report.breakdowns_by_machine} truncated={report.breakdowns_by_machine_truncated} breakdown/></div></>}</>
}
