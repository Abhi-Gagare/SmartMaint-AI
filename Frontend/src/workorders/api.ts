export type WorkOrder = { id: number; number: string; machine_id: number; machine_name: string; machine_asset_code: string; title: string; description: string | null; priority: string; order_type: string; status: string; due_date: string | null; checklist: {text:string; completed:boolean}[]; technician_notes: string | null; labor_hours: string; repair_cost: string; assigned_user_id: number | null; assigned_user_name: string | null; created_at: string; updated_at: string }
export type WorkPage = { items: WorkOrder[]; total: number; page: number; page_size: number }
export const priority = ['low','medium','high','critical'] as const
export const types = ['preventive','corrective','inspection','emergency'] as const
export const statuses = ['open','assigned','in_progress','on_hold','completed','cancelled'] as const
export const label = (v: string) => v.replace(/_/g,' ').replace(/\b\w/g, c => c.toUpperCase())
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
 let response: Response
 try { response = await fetch(`/api/work-orders${path}`, { credentials:'same-origin', ...options, headers:{'Content-Type':'application/json',...options.headers} }) } catch { throw new Error('Could not connect to the server.') }
 if (response.status === 401) { window.location.assign('/login'); throw new Error('Session expired.') }
 const data=await response.json().catch(() => null)
 if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : response.status === 422 ? 'Check the fields and try again.' : 'Could not complete the request.')
 return data as T
}
