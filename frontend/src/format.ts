// Small display helpers shared by the document and treatment screens.

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

const dateFormat: Intl.DateTimeFormatOptions = { year: 'numeric', month: 'short', day: 'numeric' }

// A full timestamp from the server (e.g. the upload time).
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, dateFormat)
}

// A plain "YYYY-MM-DD" date. Build it from its parts so time zones can't shift the day.
export function formatDay(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString(undefined, dateFormat)
}

// Local "today" as YYYY-MM-DD, used as the latest selectable date in date inputs.
export function today(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
