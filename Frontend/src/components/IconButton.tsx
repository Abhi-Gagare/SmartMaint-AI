import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react'

type IconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string
  children: ReactNode
}

/** Shared icon-only control with an explicit accessible name. */
export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton({ label, className = '', type = 'button', children, ...props }, ref) {
  return <button ref={ref} type={type} aria-label={label} title={label} className={`ui-icon-button ${className}`} {...props}>{children}</button>
})
