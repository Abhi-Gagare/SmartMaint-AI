export type MachineStatus = 'operational' | 'idle' | 'maintenance' | 'out_of_service'
export type MachineInput = { name: string; asset_code: string; machine_type: string; manufacturer: string; model_number: string; serial_number: string; installation_date: string; location: string; department: string; operational_status: MachineStatus; description: string }
export type Machine = MachineInput & { id: number; factory_id: number | null; factory_name: string | null; archived: boolean; created_at: string; updated_at: string; archived_at: string | null; has_image: boolean }
export type MachinePage = { items: Machine[]; total: number; page: number; page_size: number }
export const statusLabels: Record<MachineStatus, string> = { operational: 'Operational', idle: 'Idle', maintenance: 'Under maintenance', out_of_service: 'Out of service' }
export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  try { response = await fetch(`/api/machines${path}`, { credentials: 'same-origin', ...options, headers: { 'Content-Type': 'application/json', ...options?.headers } }) }
  catch { throw new Error('Unable to connect. Check your connection and try again.') }
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : response.status === 422 ? 'Please check the machine details and try again.' : 'Unable to complete this request. Please try again.')
  return data as T
}
export function payload(data: MachineInput) {
  return { ...data, installation_date: data.installation_date || null }
}

export async function saveMachineImage(id: number, file: File | null): Promise<void> {
  let response: Response
  try { response = await fetch(`/api/machines/${id}/image`, { method: file ? 'PUT' : 'DELETE', credentials: 'same-origin', headers: file ? { 'Content-Type': file.type } : {}, body: file || undefined }) }
  catch { throw new Error('Unable to connect while saving the image.') }
  if (response.status === 401) { window.location.assign('/login'); throw new Error('Your session has expired.') }
  if (!response.ok) { const data = await response.json().catch(() => null); throw new Error(typeof data?.detail === 'string' ? data.detail : 'Unable to save the image.') }
}
