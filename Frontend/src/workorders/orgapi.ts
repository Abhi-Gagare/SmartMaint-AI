export type Org = {id:number;name:string;role:string;user_id:number}
export type Member = {id:number;name:string;email:string;role:string}
export type Invite = {id:number;organization:string;role:string}
export async function apiOrg<T=unknown>(path:string, options:RequestInit={}):Promise<T> { const r=await fetch(`/api/organizations${path}`,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json',...options.headers}});if(r.status===401){window.location.assign('/login');throw new Error('Session expired.')}const data=await r.json().catch(()=>null);if(!r.ok)throw new Error(typeof data?.detail==='string'?data.detail:'Unable to complete request.');return data as T }
