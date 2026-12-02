export type ScheduleInput = {
  machine_id: number; title: string; description: string | null; priority: string
  interval_days: number; next_due: string; active: boolean
}
export type Schedule = ScheduleInput & {
  id: number; machine_name: string; asset_code: string; machine_archived: boolean
  due: boolean; created_at: string; updated_at: string
}
export type SchedulePage = { items: Schedule[]; total: number; page: number; page_size: number; as_of: string }

export async function preventiveApi<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/preventive${path}`, { credentials: 'same-origin', ...options, headers: { 'Content-Type': 'application/json', ...options.headers } })
  } catch { throw new Error('Unable to connect to the server. Please try again.') }
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : response.status === 422 ? 'Check the schedule details and try again.' : 'Unable to complete this request.')
  return body as T
}
