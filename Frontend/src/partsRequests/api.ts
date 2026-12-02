export type PartsRequest = { id:number; work_order_id:number; work_order_number:string; work_order_title:string; part_id:number; part_code:string; part_name:string; part_unit:string; part_archived:boolean; requester:string; quantity:string; notes:string|null; status:'pending'|'fulfilled'|'rejected'|'cancelled'; created_at:string; decided_at:string|null }
export type RequestPage = { items:PartsRequest[]; total:number; page:number; page_size:number }
export type AvailablePart = { id:number; name:string; code:string; unit:string }
export type AvailablePage = { items:AvailablePart[]; total:number; page:number; page_size:number }

export async function partsApi<T>(path:string, options:RequestInit = {}):Promise<T> {
  let response:Response
  try { response = await fetch(`/api/parts-requests${path}`, {credentials:'same-origin', ...options, headers:{'Content-Type':'application/json', ...options.headers}}) }
  catch { throw new Error('Unable to connect to the server.') }
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : response.status === 422 ? 'Check the fields and try again.' : 'Unable to complete the request.')
  return body as T
}
