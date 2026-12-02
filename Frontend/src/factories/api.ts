export type Factory = { id:number; code:string; name:string; address:string|null; archived:boolean; active_machine_count:number; created_at:string; updated_at:string }
export type FactoryPage = { items:Factory[]; total:number; page:number; page_size:number }
export async function factoryApi<T>(path:string,options:RequestInit={}):Promise<T> {
  let response:Response
  try { response=await fetch(`/api/factories${path}`,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json',...options.headers}}) }
  catch { throw new Error('Unable to connect to the server.') }
  if(response.status===401){window.location.assign('/login');throw new Error('Your session has expired.')}
  const body=await response.json().catch(()=>null)
  if(!response.ok)throw new Error(typeof body?.detail==='string'?body.detail:response.status===422?'Check the factory details and try again.':'Unable to complete the request.')
  return body as T
}
