import type { ComponentType, ReactNode } from 'react'

type NavigationItem = { id: string; path: string; shortLabel: string; icon: ComponentType<{size?: number}> }
type NavigationGroupProps = {
  label: string
  items: NavigationItem[]
  activePath?: string
  getLabel: (id: string, fallback: string) => string
  trailing?: ReactNode
}

export function NavigationGroup({ label, items, activePath, getLabel, trailing }: NavigationGroupProps) {
  if (!items.length) return null
  return <div className="dash-nav-group"><div className="dash-sidebar-label">{label}</div>{items.map(({id, path, shortLabel, icon: Icon}) => {
    const accessibleLabel = getLabel(id, shortLabel)
    return <a key={path} href={path} className={activePath === path ? 'is-active' : ''} aria-current={activePath === path ? 'page' : undefined} aria-label={accessibleLabel} title={accessibleLabel}><Icon size={19}/><span className="dash-nav-text">{accessibleLabel}</span></a>
  })}{trailing}</div>
}
