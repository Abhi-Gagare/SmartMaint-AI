import { useEffect, useMemo, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { label } from '../workorders/api'
import './calendar.css'

type CalendarEvent = {
  kind: 'work_order' | 'schedule'; id: number; date: string; title: string
  machine_name: string; asset_code: string; status: string; number: string | null; machine_archived: boolean
}
type CalendarData = { events: CalendarEvent[]; truncated: boolean }
const iso = (year: number, month: number, day: number) => `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

export default function Calendar({ role }: { role: string }) {
  const [month, setMonth] = useState(() => { const now = new Date(); return new Date(now.getFullYear(), now.getMonth(), 1) })
  const [selected, setSelected] = useState(() => { const now = new Date(); return iso(now.getFullYear(), now.getMonth(), now.getDate()) })
  const [filter, setFilter] = useState<'all' | 'work_order' | 'schedule'>('all')
  const [data, setData] = useState<CalendarData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const year = month.getFullYear(), monthIndex = month.getMonth()
  const dayCount = new Date(year, monthIndex + 1, 0).getDate()
  const start = iso(year, monthIndex, 1), end = iso(year, monthIndex, dayCount)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError(''); setData(null)
    async function load() {
      try {
        const response = await fetch(`/api/maintenance-calendar?start=${start}&end=${end}`, { credentials: 'same-origin', signal: controller.signal })
        if (response.status === 401) { window.location.assign('/login'); return }
        const body = await response.json().catch(() => null)
        if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : 'Unable to load the calendar.')
        if (!body || !Array.isArray(body.events)) throw new Error('The calendar returned an unexpected response.')
        setData(body as CalendarData)
      } catch (err) { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load the calendar.') }
      finally { if (!controller.signal.aborted) setLoading(false) }
    }
    void load()
    return () => controller.abort()
  }, [start, end, retry])

  const events = useMemo(() => (data?.events || []).filter(event => filter === 'all' || event.kind === filter), [data, filter])
  const byDate = useMemo(() => {
    const counts = new Map<string, number>()
    events.forEach(event => counts.set(event.date, (counts.get(event.date) || 0) + 1))
    return counts
  }, [events])
  const selectedEvents = events.filter(event => event.date === selected)
  function moveMonth(delta: number) {
    const next = new Date(year, monthIndex + delta, 1)
    setMonth(next); setSelected(iso(next.getFullYear(), next.getMonth(), 1))
  }
  const monthLabel = month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
  const firstDay = new Date(year, monthIndex, 1).getDay()

  return <><div className="calendar-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> MAINTENANCE CALENDAR</div><h1>Maintenance calendar</h1><p>View work-order due dates and the next active preventive schedule date.</p></div><span className="calendar-readonly">Read-only calendar</span></div><p className="calendar-note">Dates are saved as calendar dates. Preventive schedules show their next due date only; work orders and reminders are not created automatically.</p><div className="calendar-layout"><section className="dash-panel calendar-panel" aria-label="Maintenance calendar"><div className="calendar-toolbar"><div className="calendar-month"><button type="button" onClick={() => moveMonth(-1)} aria-label="Previous month"><ChevronLeft size={19}/></button><h2 aria-live="polite">{monthLabel}</h2><button type="button" onClick={() => moveMonth(1)} aria-label="Next month"><ChevronRight size={19}/></button></div><label><span className="calendar-sr">Filter event type</span><select value={filter} onChange={e => setFilter(e.target.value as typeof filter)}><option value="all">All items</option><option value="work_order">Work orders</option><option value="schedule">Preventive schedules</option></select></label></div><div className="calendar-grid" aria-busy={loading}>{days.map(day => <div className="calendar-weekday" key={day}>{day}</div>)}{Array.from({ length: firstDay }, (_, i) => <div className="calendar-blank" key={`blank-${i}`}/>)}{Array.from({ length: dayCount }, (_, i) => { const date = iso(year, monthIndex, i + 1), count = byDate.get(date) || 0; return <button type="button" className={`calendar-day ${selected === date ? 'is-selected' : ''}`} key={date} aria-pressed={selected === date} aria-label={loading ? `${date}, loading items` : error ? `${date}, items unavailable` : `${date}, ${count} ${count === 1 ? 'item' : 'items'}`} onClick={() => setSelected(date)}><span>{i + 1}</span>{count > 0 && <small>{count} {count === 1 ? 'item' : 'items'}</small>}</button> })}</div>{loading && <p className="calendar-state" role="status">Loading calendar...</p>}{error && <div className="calendar-state" role="alert">{error} <button type="button" onClick={() => setRetry(n => n + 1)}>Try again</button></div>}{data?.truncated && <p className="calendar-warning" role="alert">This month has more than 1,000 work orders or schedules. Some items are not shown. {role === 'viewer' ? 'Check Work Orders and ask a manager for the full schedule list.' : 'Check Work Orders and Preventive Maintenance for the complete lists.'}</p>}</section><section className="dash-panel calendar-details" aria-labelledby="calendar-details-title"><div className="calendar-details-head"><CalendarDays size={20}/><div><h2 id="calendar-details-title">Selected date</h2><p>{selected}</p></div></div>{loading ? <p className="calendar-state">Loading items...</p> : error ? <p className="calendar-state">Items are unavailable.</p> : selectedEvents.length ? <ul className="calendar-events">{selectedEvents.map(event => <li key={`${event.kind}-${event.id}`}><span className={`calendar-kind ${event.kind}`}>{event.kind === 'work_order' ? 'Work order' : 'Preventive schedule'}</span><h3>{event.title}</h3><p>{event.machine_name} · {event.asset_code}{event.machine_archived ? ' · Archived machine' : ''}</p><p>{event.kind === 'work_order' ? `${event.number} · ${label(event.status)}` : 'Next scheduled date'}</p>{event.kind === 'work_order' ? <a href={`/dashboard/maintenance/${event.id}`}>View work order</a> : role !== 'viewer' ? <a href="/dashboard/preventive">Manage schedules</a> : null}</li>)}</ul> : <p className="calendar-state">No {filter === 'all' ? 'items' : filter === 'schedule' ? 'preventive schedules' : 'work orders'} on this date.</p>}</section></div></>
}
