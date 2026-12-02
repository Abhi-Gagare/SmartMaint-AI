export type Fault = { id:number; work_order_id:number; work_order_number:string; machine_id:number; machine_name:string; asset_code:string; machine_archived:boolean; reporter:string; title:string; description:string; occurred_at:string; status:'submitted'|'reviewed'|'converted'|'cancelled'; breakdown_id:number|null; created_at:string; reviewed_at:string|null }
export type FaultPage = { items:Fault[]; total:number; page:number; page_size:number }
export async function faultApi<T>(path:string, options:RequestInit = {}):Promise<T> {
  let response:Response
  try { response=await fetch(`/api/fault-reports${path}`,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json',...options.headers}}) }
  catch { throw new Error('Unable to connect to the server.') }
  if(response.status===401){window.location.assign('/login');throw new Error('Your session has expired.')}
  const body=await response.json().catch(()=>null)
  if(!response.ok)throw new Error(typeof body?.detail==='string'?body.detail:response.status===422?'Check the fields and time, then try again.':'Unable to complete the request.')
  return body as T
}
