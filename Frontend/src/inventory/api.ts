export type PartInput = { code: string; name: string; unit: string; description: string | null; reorder_level: string }
export type Part = PartInput & { id: number; quantity: string; low_stock: boolean; archived: boolean; created_at: string; updated_at: string }
export type PartPage = { items: Part[]; total: number; page: number; page_size: number }
export type Movement = { id: number; quantity_change: string; balance_after: string; reason: string; created_at: string; created_by: string }
export type MovementPage = { items: Movement[]; total: number; page: number; page_size: number }

export async function inventoryApi<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try { response = await fetch(`/api/inventory${path}`, { credentials:'same-origin', ...options, headers:{'Content-Type':'application/json', ...options.headers} }) }
  catch { throw new Error('Unable to connect to the server.') }
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : response.status === 422 ? 'Check the fields and quantities, then try again.' : 'Unable to complete the request.')
  return body as T
}
