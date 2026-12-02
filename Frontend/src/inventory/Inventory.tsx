import { useEffect, useState, type FormEvent } from 'react'
import { Package, Plus } from 'lucide-react'
import { inventoryApi, type Part, type PartInput, type PartPage, type MovementPage } from './api'
import '../machines/machines.css'
import '../preventive/preventive.css'
import './inventory.css'

function PartForm({ part, close, saved }: { part: Part | null; close: () => void; saved: () => void }) {
  const [form, setForm] = useState(() => ({ code: part?.code || '', name: part?.name || '', unit: part?.unit || '', description: part?.description || '', reorder: part?.reorder_level || '0' }))
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('')
    if (!form.code.trim() || !form.name.trim() || !form.unit.trim() || !/^\d+(\.\d{1,3})?$/.test(form.reorder)) { setError('Enter a code, name, unit and a nonnegative reorder level with up to 3 decimal places.'); return }
    const data: PartInput = { code: form.code.trim(), name: form.name.trim(), unit: form.unit.trim(), description: form.description.trim() || null, reorder_level: form.reorder }
    setBusy(true)
    try { await inventoryApi(part ? `/${part.id}` : '', { method: part ? 'PUT' : 'POST', body: JSON.stringify(data) }); saved() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to save the part.') }
    finally { setBusy(false) }
  }
  return <section className="machine-panel preventive-form"><div className="machine-panel-heading"><div><h2>{part ? 'Edit part' : 'Add part'}</h2><p>New parts start at zero stock. The unit cannot change after the first stock movement.</p></div></div><form className="preventive-form-body" onSubmit={submit}><div className="preventive-fields"><label className="machine-field"><span>Part code *</span><input required maxLength={80} value={form.code} onChange={e => setForm({...form,code:e.target.value})} placeholder="e.g. BELT-01"/></label><label className="machine-field"><span>Part name *</span><input required maxLength={160} value={form.name} onChange={e => setForm({...form,name:e.target.value})}/></label><label className="machine-field"><span>Unit *</span><input required maxLength={40} value={form.unit} onChange={e => setForm({...form,unit:e.target.value})} placeholder="e.g. pieces or litres"/></label><label className="machine-field"><span>Reorder level *</span><input required type="number" min="0" step="0.001" value={form.reorder} onChange={e => setForm({...form,reorder:e.target.value})}/></label><label className="machine-field preventive-wide"><span>Description</span><textarea maxLength={5000} value={form.description} onChange={e => setForm({...form,description:e.target.value})}/></label></div>{error && <p className="preventive-error" role="alert">{error}</p>}<div className="machine-form-actions"><button type="button" className="machine-secondary" onClick={close}>Cancel</button><button className="machine-primary" disabled={busy}>{busy ? 'Saving...' : 'Save part'}</button></div></form></section>
}

function AdjustForm({ part, close, saved }: { part: Part; close: () => void; saved: () => void }) {
  const [direction, setDirection] = useState<'add' | 'remove'>('add'), [quantity, setQuantity] = useState(''), [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('')
    if (!/^\d+(\.\d{1,3})?$/.test(quantity) || Number(quantity) <= 0 || !reason.trim()) { setError('Enter a positive quantity with up to 3 decimal places and a reason.'); return }
    setBusy(true)
    try { await inventoryApi(`/${part.id}/adjustments`, { method:'POST', body:JSON.stringify({quantity_change: direction === 'remove' ? `-${quantity}` : quantity, reason:reason.trim()}) }); saved() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to adjust stock.') }
    finally { setBusy(false) }
  }
  return <section className="machine-panel preventive-form"><div className="machine-panel-heading"><div><h2>Adjust stock: {part.name}</h2><p>Current quantity: {part.quantity} {part.unit}. Each adjustment is saved in stock history.</p></div></div><form className="preventive-form-body" onSubmit={submit}><div className="preventive-fields"><label className="machine-field"><span>Adjustment type</span><select value={direction} onChange={e => setDirection(e.target.value as 'add' | 'remove')}><option value="add">Add stock</option><option value="remove">Remove stock</option></select></label><label className="machine-field"><span>Quantity ({part.unit}) *</span><input required type="number" min="0.001" step="0.001" value={quantity} onChange={e => setQuantity(e.target.value)}/></label><label className="machine-field preventive-wide"><span>Reason *</span><input required maxLength={500} value={reason} onChange={e => setReason(e.target.value)} placeholder="e.g. Received delivery or used for repair"/></label></div>{error && <p className="preventive-error" role="alert">{error}</p>}<div className="machine-form-actions"><button type="button" className="machine-secondary" onClick={close}>Cancel</button><button className="machine-primary" disabled={busy}>{busy ? 'Saving...' : 'Save adjustment'}</button></div></form></section>
}

function History({ part, close }: { part: Part; close: () => void }) {
  const [data, setData] = useState<MovementPage | null>(null), [page, setPage] = useState(1), [error, setError] = useState(''), [loading, setLoading] = useState(true)
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError('')
    inventoryApi<MovementPage>(`/${part.id}/movements?page=${page}&page_size=10`, {signal:controller.signal}).then(setData).catch(err => { if (!controller.signal.aborted) setError(err.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [part.id, page])
  const pages = Math.max(1, Math.ceil((data?.total || 0)/10))
  return <section className="machine-panel preventive-form"><div className="machine-panel-heading"><div><h2>Stock history: {part.name}</h2><p>Changes are shown newest first.</p></div><button type="button" className="machine-secondary" onClick={close}>Close</button></div>{loading ? <div className="machine-empty" role="status">Loading history...</div> : error ? <p className="preventive-error" role="alert">{error}</p> : !data?.items.length ? <div className="machine-empty">No stock movements yet.</div> : <div className="machine-table-wrap"><table className="machine-table"><thead><tr><th>Date</th><th>Change ({part.unit})</th><th>Balance ({part.unit})</th><th>Reason</th><th>Recorded by</th></tr></thead><tbody>{data.items.map(row => <tr key={row.id}><td>{new Date(row.created_at).toLocaleString()}</td><td>{Number(row.quantity_change) > 0 ? '+' : ''}{row.quantity_change}</td><td>{row.balance_after}</td><td>{row.reason}</td><td>{row.created_by}</td></tr>)}</tbody></table></div>}{data && data.total > 0 && !error && <div className="machine-pagination"><span>Page {page} of {pages}</span><div><button disabled={page<=1 || loading} onClick={() => setPage(page-1)}>Previous</button><button disabled={page>=pages || loading} onClick={() => setPage(page+1)}>Next</button></div></div>}</section>
}

export default function Inventory() {
  const [data, setData] = useState<PartPage | null>(null), [search, setSearch] = useState(''), [state, setState] = useState('active'), [page, setPage] = useState(1), [revision, setRevision] = useState(0)
  const [form, setForm] = useState<Part | 'new' | null>(null), [adjust, setAdjust] = useState<Part | null>(null), [history, setHistory] = useState<Part | null>(null)
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState<number | null>(null), [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError('')
    inventoryApi<PartPage>(`?page=${page}&page_size=10&state=${state}&search=${encodeURIComponent(search)}`, {signal:controller.signal}).then(result => { const last = Math.max(1, Math.ceil(result.total/10)); if (page>last) setPage(last); else setData(result) }).catch(err => { if (!controller.signal.aborted) setError(err.message) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [page, state, search, revision])
  function reload() { setRevision(n => n+1) }
  async function archive(part: Part) {
    if (!window.confirm(`${part.archived ? 'Restore' : 'Archive'} ${part.name}? Stock history will be retained.`)) return
    setBusy(part.id); setError('')
    try { await inventoryApi(`/${part.id}/${part.archived ? 'restore' : 'archive'}`, {method:'POST'}); setHistory(null); reload() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to update part.') }
    finally { setBusy(null) }
  }
  const pages = Math.max(1, Math.ceil((data?.total || 0)/10))
  return <><div className="machine-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> INVENTORY</div><h1>Inventory & parts</h1><p>Maintain spare-part quantities and stock history.</p></div>{!form && !adjust && <button className="machine-primary" onClick={() => { setHistory(null); setForm('new') }}><Plus size={17}/> Add part</button>}</div><p className="preventive-help">Low stock means the quantity is at or below the reorder level. Stock changes require a reason; no automatic ordering or notifications are sent.</p>{form && <PartForm key={form === 'new' ? 'new' : form.id} part={form === 'new' ? null : form} close={() => setForm(null)} saved={() => { setForm(null); setPage(1); reload() }}/>} {adjust && <AdjustForm key={adjust.id} part={adjust} close={() => setAdjust(null)} saved={() => { setAdjust(null); reload() }}/>} {history && <History key={history.id} part={history} close={() => setHistory(null)}/>}<section className="machine-panel"><div className="machine-panel-heading"><div><h2>Parts register</h2><p>Search by part code or name.</p></div>{data && !loading && <span className="machine-count">{data.total} total</span>}</div><div className="machine-toolbar"><label className="machine-search"><span className="machine-sr">Search parts</span><input value={search} onChange={e => {setSearch(e.target.value);setPage(1)}} placeholder="Search parts or codes"/></label><label><span className="machine-sr">Stock filter</span><select value={state} onChange={e => {setState(e.target.value);setPage(1)}}><option value="active">Active parts</option><option value="low">Low stock</option><option value="archived">Archived parts</option></select></label></div>{error && <p className="preventive-error" role="alert">{error}</p>}<div className="machine-table-wrap"><table className="machine-table"><thead><tr><th>Part</th><th>Quantity</th><th>Reorder level</th><th>Status</th><th>Actions</th></tr></thead><tbody>{!loading && !error && data?.items.map(part => <tr key={part.id}><td><strong>{part.name}</strong><small className="work-number">{part.code}</small></td><td>{part.quantity} {part.unit}</td><td>{part.reorder_level} {part.unit}</td><td><span className="machine-badge">{part.archived ? 'Archived' : part.low_stock ? 'Low stock' : 'In stock'}</span></td><td><div className="inventory-actions"><button onClick={() => {setForm(null);setAdjust(null);setHistory(part)}}>History</button>{!part.archived && <><button onClick={() => {setHistory(null);setAdjust(null);setForm(part)}}>Edit</button><button onClick={() => {setHistory(null);setForm(null);setAdjust(part)}}>Adjust stock</button></>}<button disabled={busy !== null} onClick={() => archive(part)}>{busy === part.id ? 'Saving...' : part.archived ? 'Restore' : 'Archive'}</button></div></td></tr>)}</tbody></table></div>{loading ? <div className="machine-empty" role="status">Loading parts...</div> : !error && !data?.items.length ? <div className="machine-empty"><span><Package size={23}/></span><strong>No parts found</strong><p>Add a part or change your filters.</p></div> : null}{data && data.total > 0 && !error && <div className="machine-pagination"><span>Page {page} of {pages} · {data.total} total</span><div><button disabled={page<=1 || loading} onClick={() => setPage(page-1)}>Previous</button><button disabled={page>=pages || loading} onClick={() => setPage(page+1)}>Next</button></div></div>}</section></>
}
