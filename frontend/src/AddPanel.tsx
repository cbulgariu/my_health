import type { ReactNode } from 'react'

/** A prominent button that opens a form below it (the browser's <details> element). */
export default function AddPanel({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="add-panel">
      {/* The summary is the clickable header of <details>; styled as a primary button. */}
      <summary className="btn btn-primary add-button">
        <span className="when-closed">+ {label}</span>
        <span className="when-open">Închide</span>
      </summary>
      {children}
    </details>
  )
}
