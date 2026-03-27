const BASE = '/api'

function getTelegramUserId(): string | null {
  try {
    const tg = (window as any).Telegram?.WebApp
    return tg?.initDataUnsafe?.user?.id?.toString() ?? null
  } catch {
    return null
  }
}

function headers(): HeadersInit {
  const h: HeadersInit = { 'Content-Type': 'application/json' }
  const uid = getTelegramUserId()
  if (uid) {
    h['X-Telegram-User-Id'] = uid
  }
  return h
}

export async function recommend(lat: number, lon: number, query: string) {
  const res = await fetch(`${BASE}/recommend`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ lat, lon, query }),
  })
  return res.json()
}

export async function getProfile() {
  const res = await fetch(`${BASE}/profile`, { headers: headers() })
  return res.json()
}

export async function getHistory() {
  const res = await fetch(`${BASE}/history`, { headers: headers() })
  return res.json()
}

export async function sendFeedback(venue_name: string, rating: number) {
  const res = await fetch(`${BASE}/feedback`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ venue_name, rating }),
  })
  return res.json()
}

export interface DetailedFeedbackPayload {
  venue_name: string
  overall: string
  fit: string
  choice: string
  negative_reason: string | null
}

export async function sendDetailedFeedback(payload: DetailedFeedbackPayload) {
  const res = await fetch(`${BASE}/feedback/detailed`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(payload),
  })
  return res.json()
}

export async function updateProfile(data: {
  preferred_cuisines?: string[]
  restrictions?: string[]
  budget_min?: number
  budget_max?: number
}) {
  const res = await fetch(`${BASE}/profile`, {
    method: 'PUT',
    headers: headers(),
    body: JSON.stringify(data),
  })
  return res.json()
}

export async function getVenue(venueId: number) {
  const res = await fetch(`${BASE}/venues/${venueId}`, { headers: headers() })
  return res.json()
}

export async function confirmVisit(venue_id: number) {
  const res = await fetch(`${BASE}/visit/confirm`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ venue_id }),
  })
  return res.json()
}
