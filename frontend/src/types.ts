// Shapes of the data the backend API sends us. Keep in sync with backend/app/schemas.

export type Category = 'lab_test' | 'consultation' | 'imaging'

export const CATEGORIES: { value: Category; label: string; description: string }[] = [
  {
    value: 'lab_test',
    label: 'Analize de laborator',
    description:
      'Rezultatele analizelor de sânge, urină și alte analize de laborator. Adaugă fiecare buletin cu data recoltării, ca să-l găsești ușor și să poți compara valorile în timp.',
  },
  {
    value: 'consultation',
    label: 'Consultații',
    description:
      'Rapoarte și scrisori medicale de la vizitele la medic: diagnostice, recomandări și planuri de urmărire, ordonate după data vizitei.',
  },
  {
    value: 'imaging',
    label: 'Imagistică',
    description:
      'Investigații imagistice și rapoartele lor: radiografie, ecografie, CT, RMN și altele asemenea.',
  },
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
  has_text: boolean // false = no readable text (e.g. a scan): the assistant cannot use it
}

// ---- treatments ----

export type TreatmentStatus = 'ongoing' | 'completed'

export type TreatmentFile = {
  id: string
  original_filename: string
  size_bytes: number
  has_text: boolean
  created_at: string
}

export type Treatment = {
  id: string
  name: string
  start_date: string
  end_date: string | null
  reason: string | null
  dose: string | null
  doctor: string | null
  facility: string | null
  notes: string | null
  had_side_effects: boolean
  created_at: string
  status: TreatmentStatus
  files: TreatmentFile[]
}

// The form values (strings; an empty optional one means "none").
export type TreatmentFields = {
  name: string
  start_date: string
  end_date: string
  reason: string
  dose: string
  doctor: string
  facility: string
  notes: string
  had_side_effects: boolean
}

export const EMPTY_TREATMENT_FIELDS: TreatmentFields = {
  name: '',
  start_date: '',
  end_date: '',
  reason: '',
  dose: '',
  doctor: '',
  facility: '',
  notes: '',
  had_side_effects: false,
}

// ---- personal assistant ----

export type ChatSource = {
  type: 'document' | 'prescription' | 'treatment'
  id: string
  title: string
  date: string
}

/** What the server sends back, one per line (see backend/app/routers/assistant.py). */
export type ChatEvent =
  | { type: 'token' | 'status' | 'error'; text: string }
  | { type: 'sources'; items: ChatSource[] }
  | { type: 'done' }
  | { type: 'ping' } // keep-alive while the model thinks; the page ignores it

export type ChatTurn = { role: 'user' | 'assistant'; content: string }
