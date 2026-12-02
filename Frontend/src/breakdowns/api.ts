export type BreakdownInput = { machine_id: number; work_order_id: number | null; title: string; description: string; resolution: string | null; started_at: string; ended_at: string | null }
export type Breakdown = BreakdownInput & { id: number; machine_name: string; asset_code: string; machine_archived: boolean; work_order_number: string | null; status: 'open' | 'resolved'; downtime_minutes: number | null; created_at: string; updated_at: string }
export type BreakdownPage = { items: Breakdown[]; total: number; page: number; page_size: number }

export async function breakdownApi<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try { response = await fetch(`/api/breakdowns${path}`, { credentials: 'same-origin', ...options, headers: { 'Content-Type': 'application/json', ...options.headers } }) }
  catch { throw new Error('Unable to connect to the server.') }
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : response.status === 422 ? 'Check the details and make sure the times are valid and not in the future.' : 'Unable to complete this request.')
  return body as T
}
