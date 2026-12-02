import { useEffect, useRef, useState } from 'react'
import { Bell } from 'lucide-react'
import { IconButton } from '../components/IconButton'
import { loadReminders, reminderLabel, type ReminderPage } from './api'
import './reminders.css'

export default function ReminderBell() {
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<ReminderPage | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = (event: MouseEvent) => { if (!ref.current?.contains(event.target as Node)) setOpen(false) }
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', close); document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', escape) }
  }, [])
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    setLoading(true); setError(''); setData(null)
    loadReminders(1, 3, controller.signal).then(setData).catch(err => { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load reminders.') }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [open])
  return <div className="dash-popover-wrap" ref={ref}><IconButton className="dash-icon-button" label="Work reminders" aria-expanded={open} aria-controls="work-reminder-popover" onClick={() => setOpen(value => !value)}><Bell size={19}/></IconButton>{open && <div id="work-reminder-popover" className="dash-popover dash-notification-popover reminder-popover"><strong>Work reminders</strong>{loading ? <p role="status">Loading reminders...</p> : error ? <p role="alert">{error}</p> : !data?.total ? <p>No work reminders right now.</p> : <><p>{data.total} active {data.total === 1 ? 'reminder' : 'reminders'}</p><ul>{data.items.map(item => <li key={item.work_order_id}><a href={`/dashboard/maintenance/${item.work_order_id}`}><span>{reminderLabel(item.kind)}</span><strong>{item.title}</strong></a></li>)}</ul></>}<a href="/dashboard/notifications">View work reminders</a></div>}</div>
}
