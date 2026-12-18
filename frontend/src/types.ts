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

export type DocumentItem = {
  id: string
  original_filename: string
  category: Category
  created_at: string
  size_bytes: number
}
