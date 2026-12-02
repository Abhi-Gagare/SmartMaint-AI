export type Reminder = {
  work_order_id: number; number: string; title: string; machine_name: string; asset_code: string
  due_date: string | null; status: string; priority: string; kind: 'overdue' | 'due_today' | 'assigned'
}
export type ReminderPage = { items: Reminder[]; total: number; page: number; page_size: number; as_of: string }

export async function loadReminders(page = 1, pageSize = 10, signal?: AbortSignal): Promise<ReminderPage> {
  const response = await fetch(`/api/reminders?page=${page}&page_size=${pageSize}`, { credentials: 'same-origin', signal })
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Unable to load work reminders.')
  if (!data || !Array.isArray(data.items) || typeof data.total !== 'number') throw new Error('Unable to load work reminders.')
  return data as ReminderPage
}

export function reminderLabel(kind: Reminder['kind']) {
  return kind === 'overdue' ? 'Overdue' : kind === 'due_today' ? 'Due today' : 'Assigned to you'
}
