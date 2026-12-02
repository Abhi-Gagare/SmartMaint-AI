import { useEffect, useState, type FormEvent } from 'react'
import { apiOrg, type Member, type Org } from './orgapi'
import '../machines/machines.css'

type Employee = Member & { department: string | null; active: boolean }
type Pending = { id: number; email: string; full_name: string; role: string; expires_at: string }
async function activationApi<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api/employee-activations${path}`, { credentials: 'same-origin', ...options, headers: { 'Content-Type': 'application/json', ...options.headers } })
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : 'Unable to complete request.')
  return body as T
}
export default function Users() {
  const [org, setOrg] = useState<Org | null>(null), [users, setUsers] = useState<Employee[]>([]), [pending, setPending] = useState<Pending[]>([])
  const [error, setError] = useState(''), [message, setMessage] = useState(''), [busy, setBusy] = useState(false)
  const [name, setName] = useState(''), [email, setEmail] = useState(''), [role, setRole] = useState('technician'), [department, setDepartment] = useState('')
  const [editing, setEditing] = useState<Employee | null>(null), [editRole, setEditRole] = useState(''), [editDepartment, setEditDepartment] = useState('')
  const load = async () => {
    const current = await apiOrg<Org>('/current'); setOrg(current)
    if (current.role !== 'admin') throw new Error('Admin access required.')
    const [members, invitations] = await Promise.all([apiOrg<Employee[]>('/members'), activationApi<Pending[]>('/pending')])
    setUsers(members); setPending(invitations)
  }
  useEffect(() => { load().catch(e => setError(e.message)) }, [])
  const invite = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError(''); setMessage('')
    try { await activationApi('/invite', { method: 'POST', body: JSON.stringify({ full_name: name, email, role, department }) }); setName(''); setEmail(''); setDepartment(''); setMessage('Invitation sent. The recipient can activate their account using the email link.'); await load() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to invite.') } finally { setBusy(false) }
  }
  const change = async (path: string, method: string, body?: unknown, success = 'Member updated.') => {
    setBusy(true); setError(''); setMessage('')
    try { await apiOrg(path, { method, body: body ? JSON.stringify(body) : undefined }); await load(); setMessage(success); return true }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to update member.'); return false } finally { setBusy(false) }
  }
  const saveEdit = async (e: FormEvent) => {
    e.preventDefault(); if (!editing) return
    if (await change(`/members/${editing.id}`, 'PUT', { role: editRole, department: editDepartment }, 'Employee details updated.')) setEditing(null)
  }
  const revoke = async (id: number) => {
    setError(''); setMessage('')
    try { await activationApi(`/pending/${id}`, { method: 'DELETE' }); await load(); setMessage('Invitation revoked.') } catch (e) { setError(e instanceof Error ? e.message : 'Unable to revoke.') }
  }
  return <><div className="machine-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> USER MANAGEMENT</div><h1>User management</h1><p>Manage access for the selected organization.</p></div></div>
    {error && <div className="machine-error" role="alert">{error}</div>}{message && <div className="auth-notice" role="status">{message}</div>}
    {org?.role === 'admin' && <><section className="machine-panel machine-form"><div className="machine-form-title"><h2>Invite an employee</h2><p>Employees receive a one-time activation link and choose their own password.</p></div><form className="machine-form-grid" onSubmit={invite}><label className="machine-field"><span>Employee name *</span><input required maxLength={150} value={name} onChange={e => setName(e.target.value)}/></label><label className="machine-field"><span>Email *</span><input type="email" required value={email} onChange={e => setEmail(e.target.value)}/></label><label className="machine-field"><span>Role *</span><select value={role} onChange={e => setRole(e.target.value)}><option value="manager">Maintenance Manager</option><option value="technician">Technician</option><option value="viewer">Viewer</option></select></label><label className="machine-field"><span>Department</span><input maxLength={150} value={department} onChange={e => setDepartment(e.target.value)}/></label><div><button className="machine-primary" disabled={busy}>{busy ? 'Please wait...' : 'Send invitation'}</button></div></form></section>
    <section className="machine-panel machine-form work-section"><div className="machine-form-title"><h2>Members</h2><p>Removing an employee deactivates their access and preserves their records. You can reactivate them later.</p></div><div className="machine-table-wrap"><table className="machine-table"><thead><tr><th>Name</th><th>Email</th><th>Department</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>{users.map(u => <tr key={u.id}><td>{u.name}</td><td>{u.email}</td><td>{u.department || '—'}</td><td>{u.role === 'manager' ? 'Maintenance Manager' : u.role}</td><td>{u.active ? 'Active' : 'Inactive'}</td><td>{u.id !== org.user_id && <div className="employee-actions"><button type="button" className="machine-secondary" disabled={busy} onClick={() => { setEditing(u); setEditRole(u.role); setEditDepartment(u.department || ''); setError(''); setMessage('') }}>Edit</button>{u.active ? <button type="button" className="machine-secondary" disabled={busy} onClick={() => { if (window.confirm(`Remove ${u.name} from this organization? Their access will be deactivated and historical records will be kept.`)) void change(`/members/${u.id}`, 'DELETE', undefined, 'Employee access removed. Historical records were preserved.') }}>Remove employee</button> : <button type="button" className="machine-secondary" disabled={busy} onClick={() => { if (window.confirm(`Reactivate ${u.name}'s access?`)) void change(`/members/${u.id}/status`, 'PUT', { active: true }, 'Employee access reactivated.') }}>Reactivate</button>}</div>}</td></tr>)}</tbody></table></div>
    {editing && <form className="employee-edit machine-form-grid" onSubmit={saveEdit} aria-label={`Edit ${editing.name}`}><div className="machine-field-wide"><h3>Edit employee</h3><p>{editing.name} · {editing.email}</p><p>Name and email are account details and cannot be changed here.</p></div><label className="machine-field"><span>Role</span><select value={editRole} onChange={e => setEditRole(e.target.value)}><option value="admin">Admin</option><option value="manager">Maintenance Manager</option><option value="technician">Technician</option><option value="viewer">Viewer</option></select></label><label className="machine-field"><span>Department</span><input maxLength={150} value={editDepartment} onChange={e => setEditDepartment(e.target.value)}/></label><div className="employee-actions machine-field-wide"><button type="submit" className="machine-primary" disabled={busy}>Save changes</button><button type="button" className="machine-secondary" disabled={busy} onClick={() => setEditing(null)}>Cancel</button></div></form>}</section>
    <section className="machine-panel machine-form work-section"><h2>Pending invitations</h2>{pending.length ? pending.map(i => <div className="work-invite-row" key={i.id}><span>{i.full_name} · {i.email} · {i.role} · Expires {new Date(i.expires_at).toLocaleString()}</span><button type="button" className="machine-secondary" onClick={() => void revoke(i.id)}>Revoke</button></div>) : <p className="work-empty">No pending invitations.</p>}</section></>}
  </>
}
