import { IconButton } from '../components/IconButton'
import { NavigationGroup } from '../components/NavigationGroup'
import Users from '../workorders/Users'
import { apiOrg, type Org } from '../workorders/orgapi'
import Team from '../workorders/Team'
import WorkOrders from '../workorders/WorkOrders'
import Preventive from '../preventive/Preventive'
import Calendar from '../calendar/Calendar'
import ReminderBell from '../reminders/ReminderBell'
import Reminders from '../reminders/Reminders'
import Breakdowns from '../breakdowns/Breakdowns'
import Reports from '../reports/Reports'
import Inventory from '../inventory/Inventory'
import PartsRequests from '../partsRequests/PartsRequests'
import FaultReports from '../faultReports/FaultReports'
import TeamWorkload from '../teamWorkload/TeamWorkload'
import WorkResources from '../workorders/WorkResources'
import Factories from '../factories/Factories'
import OrganizationSettings from '../factories/OrganizationSettings'
import MachineManagement from '../machines/MachineManagement'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Activity, ChevronDown, Command, LogOut, Menu, Search, ShieldCheck, X } from 'lucide-react'
import { postAuth } from '../authApi'
import { modules } from './modules'
import { Overview } from './Overview'
import './dashboard.css'
import './tokens.css'
import './shell.css'
import './refresh.css'

type Account = { full_name: string; email: string; company: string }
export default function Dashboard({ path }: { path: string }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [loading, setLoading] = useState(true)
  const [organization, setOrganization] = useState<Org | null>(null)
  const [allowedModules, setAllowedModules] = useState<string[]>([])
  const [routeState, setRouteState] = useState<'loading' | 'allowed' | 'forbidden' | 'missing' | 'error'>('loading')
  const [error, setError] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [isDesktop, setIsDesktop] = useState(() => window.matchMedia('(min-width: 851px)').matches)
  const [desktopSidebarOpen, setDesktopSidebarOpen] = useState(() => {
    try { return sessionStorage.getItem('smartmaint-sidebar') !== 'closed' } catch { return true }
  })
  const sidebarVisible = isDesktop || sidebarOpen
  const navigationExpanded = isDesktop ? desktopSidebarOpen : sidebarOpen
  const sidebarRef = useRef<HTMLElement>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const [profileOpen, setProfileOpen] = useState(false)
  const [query, setQuery] = useState('')
  const profileRef = useRef<HTMLDivElement>(null)
  const active = modules.find(module => module.path === path || ((module.path === '/dashboard/machines' || module.path === '/dashboard/maintenance') && path.startsWith(module.path + '/')))
  const visibleModules = modules.filter(module => allowedModules.includes(module.id))
  const groupDefinitions = [
    { label: 'Overview', ids: ['overview', 'today', 'task_history'] },
    { label: 'Maintenance', ids: ['machines', 'work_orders', 'calendar', 'preventive', 'breakdowns', 'inventory', 'checklists', 'fault_reports', 'parts_requests', 'job_notes'] },
    { label: 'Insights', ids: ['monitoring', 'diagnosis', 'alerts', 'notifications', 'team_performance', 'reports'] },
    { label: 'Organization', ids: ['users', 'factories', 'audit_logs', 'settings'] },
  ]
  const navigationLabel = (id: string, fallback: string) => {
    if (id === 'overview') return organization?.role === 'admin' ? 'Company Overview' : organization?.role === 'manager' ? 'Maintenance Overview' : organization?.role === 'technician' ? 'My Dashboard' : 'Read-only Overview'
    if (id === 'work_orders') return organization?.role === 'technician' ? 'Assigned Work Orders' : organization?.role === 'viewer' ? 'Work Order Status' : fallback
    if (id === 'machines' && (organization?.role === 'technician' || organization?.role === 'viewer')) return 'Machine Details'
    if (id === 'breakdowns' && organization?.role === 'viewer') return 'Breakdown History'
    if (id === 'users' && organization?.role === 'admin') return 'Employees & Permissions'
    if (id === 'inventory' && organization?.role === 'manager') return 'Inventory & Parts Approvals'
    if (id === 'today' && organization?.role === 'technician') return "My Today's Tasks"
    return fallback
  }
  useLayoutEffect(() => {
    const oldRestoration = window.history.scrollRestoration
    window.history.scrollRestoration = 'manual'
    window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
    return () => { window.history.scrollRestoration = oldRestoration }
  }, [path])
  useEffect(() => {
    const query = window.matchMedia('(min-width: 851px)')
    const update = () => { setIsDesktop(query.matches); setSidebarOpen(false) }
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])
  useEffect(() => { if (sidebarRef.current) sidebarRef.current.inert = !sidebarVisible }, [sidebarVisible])
  useEffect(() => {
    if (isDesktop || !sidebarOpen) return
    const previous = document.activeElement as HTMLElement | null
    const oldOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    sidebarRef.current?.querySelector<HTMLButtonElement>('.dash-sidebar-close')?.focus()
    const trap = (event: KeyboardEvent) => {
      if (event.key !== 'Tab' || !sidebarRef.current) return
      const focusable = Array.from(sidebarRef.current.querySelectorAll<HTMLElement>('a[href], button:not(:disabled)')).filter(element => element.getClientRects().length > 0)
      if (!focusable.length) return
      if (event.shiftKey && document.activeElement === focusable[0]) { event.preventDefault(); focusable[focusable.length - 1].focus() }
      else if (!event.shiftKey && document.activeElement === focusable[focusable.length - 1]) { event.preventDefault(); focusable[0].focus() }
    }
    document.addEventListener('keydown', trap)
    return () => { document.body.style.overflow = oldOverflow; document.removeEventListener('keydown', trap); previous?.focus() }
  }, [isDesktop, sidebarOpen])
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); searchRef.current?.focus() }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [])
  const toggleSidebar = () => {
    if (!isDesktop) { setSidebarOpen(open => !open); return }
    setDesktopSidebarOpen(open => {
      const next = !open
      try { sessionStorage.setItem('smartmaint-sidebar', next ? 'open' : 'closed') } catch { /* Storage is optional. */ }
      return next
    })
  }
  useEffect(() => {
    const controller = new AbortController()
    const timeout = window.setTimeout(() => {
      setError('The server is taking too long to respond. Check that the backend and database are running, then try again.')
      setLoading(false)
      controller.abort()
    }, 10000)
    fetch('/api/auth/session', { credentials: 'same-origin', signal: controller.signal }).then(async response => {
      if (response.status === 401) { window.location.replace('/login'); return }
      if (!response.ok) throw new Error('Unable to verify your session.')
      const data: unknown = await response.json()
      if (!data || typeof data !== 'object' || typeof (data as Account).full_name !== 'string' || typeof (data as Account).email !== 'string' || typeof (data as Account).company !== 'string') throw new Error('Invalid session response.')
      setAccount(data as Account)
    }).catch(err => { if (err.name !== 'AbortError') setError('Unable to verify your session. Check the backend and try again.') }).finally(() => { window.clearTimeout(timeout); if (!controller.signal.aborted) setLoading(false) })
    return () => { window.clearTimeout(timeout); controller.abort() }
  }, [])
  useEffect(() => {
    if (!account) return
    const controller = new AbortController()
    const timeout = window.setTimeout(() => { setRouteState('error'); controller.abort() }, 10000)
    async function loadAccess() {
      try {
        const [org, nav, route] = await Promise.all([
          apiOrg<Org>('/current', { signal: controller.signal }),
          fetch('/api/access/navigation', { credentials: 'same-origin', signal: controller.signal }),
          fetch(`/api/access/route?path=${encodeURIComponent(path)}`, { credentials: 'same-origin', signal: controller.signal }),
        ])
        if (nav.status === 401 || route.status === 401) { window.location.replace('/login'); return }
        if (!nav.ok) throw new Error('Unable to load permissions.')
        const policy: { role: string; allowed: string[] } = await nav.json()
        if (policy.role !== org.role || !Array.isArray(policy.allowed)) throw new Error('Invalid permission response.')
        if (!controller.signal.aborted) {
          setOrganization(org); setAllowedModules(policy.allowed)
          setRouteState(route.ok ? 'allowed' : route.status === 403 ? 'forbidden' : route.status === 404 ? 'missing' : 'error')
        }
      } catch { if (!controller.signal.aborted) setRouteState('error') } finally { window.clearTimeout(timeout) }
    }
    void loadAccess()
    return () => { window.clearTimeout(timeout); controller.abort() }
  }, [account, path])
  useEffect(() => {
    const close = (event: MouseEvent) => { if (!profileRef.current?.contains(event.target as Node)) setProfileOpen(false) }
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') { setProfileOpen(false); setSidebarOpen(false) } }
    document.addEventListener('mousedown', close); document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', escape) }
  }, [])
  const signOut = async () => { try { await postAuth('/api/auth/logout', {}); window.location.assign('/') } catch { setError('Unable to sign out. Please try again.') } }
  if (loading || !account) return <main className="dash-session"><div className="dash-session-card"><Activity size={28}/><h1>{loading ? 'Checking your session' : 'Unable to load your workspace'}</h1><p>{loading ? 'Please wait a moment.' : error || 'Please sign in to continue.'}</p>{!loading && <div><button type="button" onClick={() => window.location.reload()}>Try again</button><a href="/login">Return to sign in</a></div>}</div></main>
  const matches = query.trim() ? visibleModules.filter(item => item.label.toLowerCase().includes(query.trim().toLowerCase())) : []
  const initials = account.full_name.trim().split(/\s+/).slice(0, 2).map(part => part[0]).join('').toUpperCase() || 'U'
  return <div className={`dashboard-app ${isDesktop && !desktopSidebarOpen ? 'is-sidebar-collapsed' : ''}`}><a className="dash-skip" href="#dashboard-main">Skip to content</a>{!isDesktop && sidebarOpen && <button className="dash-scrim" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}
    <aside ref={sidebarRef} className={`dash-sidebar ${sidebarVisible ? 'is-open' : ''}`} id="dashboard-navigation" aria-hidden={!sidebarVisible}><a className="dash-brand" href="/dashboard"><span className="dash-brand-icon"><Activity size={21}/></span><span className="dash-brand-copy">SmartMaint <b>AI</b><small>INTELLIGENT MAINTENANCE</small></span></a><IconButton label="Close navigation" className="dash-sidebar-close" onClick={() => setSidebarOpen(false)}><X size={20}/></IconButton><nav aria-label="Dashboard navigation">{groupDefinitions.map(group => { const items = group.ids.map(id => visibleModules.find(item => item.id === id)).filter((item): item is NonNullable<typeof item> => Boolean(item)); if (!items.length) return null; return <NavigationGroup key={group.label} label={group.label} items={items} activePath={active?.path} getLabel={navigationLabel}/> })}</nav><div className="dash-sidebar-bottom"><a className="dash-workspace-link" href="/dashboard/team" title="Organization and team"><ShieldCheck size={18}/><span>{organization ? `${organization.name} - ${organization.role}` : 'Organization & team'}</span></a><div className="dash-sidebar-help"><div><strong>Your workspace</strong><p>Built for smarter maintenance.</p></div></div><a className="dash-back-link" href="/">Back to website</a></div></aside>
    <div className="dash-shell"><header className="dash-topbar"><div className="dash-top-left"><IconButton ref={menuButtonRef} className="dash-mobile-menu dash-icon-button" onClick={toggleSidebar} label={navigationExpanded ? 'Collapse navigation' : 'Expand navigation'} aria-controls="dashboard-navigation" aria-expanded={navigationExpanded}><Menu size={20}/></IconButton><div className="dash-top-brand"><Activity size={19}/><span>SmartMaint <b>AI</b></span></div><div className="dash-search-wrap"><Search size={18}/><input ref={searchRef} aria-label="Search dashboard modules" placeholder="Search modules..." value={query} onChange={e => setQuery(e.target.value)} /><span className="dash-search-shortcut"><Command size={12}/> K</span>{query.trim() && <div className="dash-search-results" aria-live="polite">{matches.length ? matches.map(item => <a key={item.path} href={item.path}>{item.label}</a>) : <span>No matching modules</span>}</div>}</div></div><div className="dash-top-actions"><a href="/dashboard/team" className="dash-workspace-chip" title="Switch organization"><span className="dash-workspace-dot"/>{organization?.name || 'Workspace'}<ChevronDown size={14}/></a>{allowedModules.includes('notifications') && <ReminderBell/>}<div className="dash-top-divider"/><div className="dash-popover-wrap" ref={profileRef}><button className="dash-user-button" aria-label="Open user menu" aria-expanded={profileOpen} onClick={() => { setProfileOpen(!profileOpen) }}><span className="dash-avatar">{initials}</span><span className="dash-user-name"><strong>{account.full_name}</strong><small>{account.company}</small></span><ChevronDown size={15}/></button>{profileOpen && <div className="dash-popover dash-profile-popover"><strong>{account.full_name}</strong><p>{account.email}</p><span>{account.company}</span><button onClick={signOut}><LogOut size={16}/> Sign out</button></div>}</div><button className="dash-logout" onClick={signOut}><LogOut size={17}/><span>Logout</span></button></div></header>
      {error && <div className="dash-inline-error" role="alert">{error}</div>}<main id="dashboard-main" className="dash-main">{routeState === 'loading' ? <div className="machine-empty" role="status">Checking permissions...</div> : routeState === 'forbidden' ? <section className="dash-panel dash-module-empty"><h1>Access denied</h1><p>You do not have permission to view this page.</p><a href="/dashboard">Return to overview</a></section> : routeState === 'missing' ? <section className="dash-panel dash-module-empty"><h1>Page not found</h1><a href="/dashboard">Return to overview</a></section> : routeState === 'error' ? <section className="dash-panel dash-module-empty"><h1>Unable to verify access</h1><p>Check the connection and try again.</p></section> : path === '/dashboard/users' ? (organization?.role === 'admin' ? <Users/> : <section className="dash-panel dash-module-empty"><h1>Admin access required</h1></section>) : path === '/dashboard/team' ? <Team/> : path === '/dashboard/preventive' ? <Preventive/> : path === '/dashboard/calendar' ? <Calendar role={organization?.role ?? ''}/> : path === '/dashboard/notifications' ? <Reminders role={organization?.role ?? ''}/> : path === '/dashboard/breakdowns' ? <Breakdowns role={organization?.role ?? ''}/> : path === '/dashboard/reports' ? <Reports/> : path === '/dashboard/inventory' ? <Inventory/> : path === '/dashboard/parts-requests' ? <PartsRequests role={organization?.role ?? ''}/> : path === '/dashboard/fault-reports' ? <FaultReports role={organization?.role ?? ''}/> : path === '/dashboard/team-performance' ? <TeamWorkload/> : path === '/dashboard/checklists' ? <WorkResources kind="checklists"/> : path === '/dashboard/job-notes' ? <WorkResources kind="notes"/> : path === '/dashboard/factories' ? <Factories/> : path === '/dashboard/settings' ? <OrganizationSettings onUpdated={name => setOrganization(current => current ? {...current, name} : current)}/> : active?.path === '/dashboard' ? <Overview role={organization?.role ?? ''} canViewAlerts={allowedModules.includes('alerts')} canViewNotifications={allowedModules.includes('notifications')}/> : active?.path === '/dashboard/machines' ? <MachineManagement path={path} role={organization?.role ?? null}/> : active?.path === '/dashboard/maintenance' ? <WorkOrders path={path} role={organization?.role ?? null} userId={organization?.user_id ?? null}/> : path === '/dashboard/today' ? <WorkOrders path="/dashboard/maintenance" role={organization?.role ?? null} userId={organization?.user_id ?? null} today/> : path === '/dashboard/task-history' ? <WorkOrders path="/dashboard/maintenance" role={organization?.role ?? null} userId={organization?.user_id ?? null} history/> : active ? <><div className="dash-heading"><div><div className="dash-breadcrumb">WORKSPACE <span>/</span> {active.shortLabel.toUpperCase()}</div><h1>{navigationLabel(active.id, active.label)}</h1><p>{active.description}</p></div></div><section className="dash-panel dash-module-empty"><span className="dash-module-icon"><active.icon size={28}/></span><h2>{navigationLabel(active.id, active.label)}</h2><p>{active.description}</p>{(active.id === 'checklists' || active.id === 'job_notes') && <a href="/dashboard/maintenance">Open work orders</a>}<a href="/dashboard">Return to overview</a></section></> : <section className="dash-panel dash-module-empty"><h1>Page not found</h1><p>This dashboard page does not exist.</p><a href="/dashboard">Return to overview</a></section>}</main><div className="dash-footer"><span>SmartMaint AI <span> / </span> Your maintenance workspace</span><span>Built for your operations</span></div></div></div>
}
