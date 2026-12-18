// Shapes of the data the backend API sends us. Keep in sync with backend/app/schemas.

export type Category = 'lab_test' | 'consultation' | 'imaging'

export const CATEGORIES: { value: Category; label: string }[] = [
  { value: 'lab_test', label: 'Laboratory tests' },
  { value: 'consultation', label: 'Consultations' },
  { value: 'imaging', label: 'Imaging' },
]

export function categoryLabel(category: Category): string {
  return CATEGORIES.find((c) => c.value === category)?.label ?? category
}

export type User = { id: string; email: string; created_at: string }

// What login / register / Google sign-in / `me` all return.
export type Auth = { user: User; csrf_token: string }

// The descriptive fields a user fills in (as form strings; an empty optional one means "none").
export type DocumentFields = {
  title: string
  document_date: string // "YYYY-MM-DD"
  facility: string
  doctor: string
  notes: string
}

export const EMPTY_FIELDS: DocumentFields = {
  title: '',
  document_date: '',
  facility: '',
  doctor: '',
  notes: '',
}

export type DocumentItem = {
  id: string
  title: string
  document_date: string
  facility: string | null
  doctor: string | null
  notes: string | null
  original_filename: string
  category: Category
  created_at: string
  size_bytes: number
}
