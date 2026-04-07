const BASE = import.meta.env.BASE_URL + 'api'

function getTelegramUserId(): string | null {
  try {
    const tg = (window as any).Telegram?.WebApp
    return tg?.initDataUnsafe?.user?.id?.toString() ?? null
  } catch {
    return null
  }
}

function authHeaders(): HeadersInit {
  const h: HeadersInit = { 'Content-Type': 'application/json' }
  const uid = getTelegramUserId()
  if (uid) h['X-Telegram-User-Id'] = uid
  return h
}

export interface UserProfile {
  id: number
  phone: string | null
  username: string | null
  is_guest: number
  onboarding_done: number
  preferred_cuisines: string[]
  restrictions: string[]
  budget_min: number
  budget_max: number
  home_address: string | null
  home_lat: number | null
  home_lon: number | null
  work_address: string | null
  work_lat: number | null
  work_lon: number | null
  profile_notes: string | null
  consent_terms: number
  consent_data: number
  consent_food_prefs: number
  consent_marketing: number
  is_new?: boolean
}

export interface ParsedProfile {
  restrictions: string[]
  cuisines: string[]
  work_address: string | null
  home_address: string | null
  trusted_venues: string[]
  notes: string | null
}

export async function authPhone(
  phone: string,
  telegramId: string,
): Promise<UserProfile> {
  const res = await fetch(`${BASE}/auth/phone`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ phone, telegram_id: telegramId }),
  })
  if (!res.ok) throw new Error(`auth/phone failed: ${res.status}`)
  return res.json()
}

export async function getProfile(): Promise<UserProfile> {
  const res = await fetch(`${BASE}/profile`, { headers: authHeaders() })
  if (res.status === 404) throw new NotFoundError('profile not found')
  if (!res.ok) throw new Error(`getProfile failed: ${res.status}`)
  return res.json()
}

export async function updateProfile(data: Partial<{
  preferred_cuisines: string[]
  restrictions: string[]
  budget_max: number
  home_address: string
  work_address: string
  profile_notes: string
  is_guest: number
  onboarding_done: number
  consent_terms: number
  consent_data: number
  consent_food_prefs: number
  consent_marketing: number
}>): Promise<void> {
  const res = await fetch(`${BASE}/profile`, {
    method: 'PUT',
    headers: authHeaders(),
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(`updateProfile failed: ${res.status}`)
}

export async function parseProfileText(text: string): Promise<ParsedProfile> {
  const res = await fetch(`${BASE}/profile/parse`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ text }),
  })
  if (!res.ok) throw new Error(`parseProfile failed: ${res.status}`)
  return res.json()
}

export async function geocodeAddress(address: string): Promise<{ lat: number; lon: number; display: string } | null> {
  try {
    const res = await fetch(`${BASE}/geocode`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ address }),
    })
    if (!res.ok) return null
    return res.json()
  } catch {
    return null
  }
}

export async function recommend(lat: number, lon: number, query: string) {
  const res = await fetch(`${BASE}/recommend`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ lat, lon, query }),
  })
  return res.json()
}

export async function generateCombos(venueId: number, query: string) {
  const res = await fetch(`${BASE}/venue/combos`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ venue_id: venueId, query }),
  })
  return res.json()
}

export async function getHistory() {
  const res = await fetch(`${BASE}/history`, { headers: authHeaders() })
  return res.json()
}

export async function sendFeedback(venue_name: string, rating: number) {
  const res = await fetch(`${BASE}/feedback`, {
    method: 'POST',
    headers: authHeaders(),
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
    headers: authHeaders(),
    body: JSON.stringify(payload),
  })
  return res.json()
}

export interface CatalogVenue {
  id: number
  name: string
  address: string | null
  lat: number | null
  lon: number | null
  cuisine: string[]
  avg_check: number | null
  venue_type: string | null
  venue_type_label: string | null
  rating_2gis: number | null
  rating_yandex: number | null
  url_2gis: string | null
  url_yandex: string | null
  cover_photo_url: string | null
}

export async function getVenuesCatalog(): Promise<CatalogVenue[]> {
  const res = await fetch(`${BASE}/venues/catalog`, { headers: authHeaders() })
  if (!res.ok) return []
  return res.json()
}

export async function getVenue(venueId: number) {
  const res = await fetch(`${BASE}/venues/${venueId}`, { headers: authHeaders() })
  return res.json()
}

export async function submitVisitSurvey(payload: {
  venue_id: number
  venue_name: string
  visited: boolean
  rating?: number | null
  will_return?: boolean | null
  comment?: string
}): Promise<void> {
  const uid = getTelegramUserId()
  await fetch(`${BASE}/survey/submit`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ ...payload, user_id: uid ? parseInt(uid) : undefined }),
  })
}

export async function getSubscriptions(): Promise<number[]> {
  const uid = getTelegramUserId()
  if (!uid) return []
  const res = await fetch(`${BASE}/events/subscriptions?user_id=${uid}`, { headers: authHeaders() })
  if (!res.ok) return []
  const data: { venue_id: number }[] = await res.json()
  return data.map(s => s.venue_id)
}

export class NotFoundError extends Error {}

export interface DeliverySource {
  type: string    // "own" | "chibbis" | "yandex_eda"
  url: string | null
  note: string | null
}

export interface VenueEvent {
  id: number
  venue_id: number | null
  title: string
  description: string | null
  type: 'event' | 'promo' | 'discount' | 'lunch' | 'regular'
  category: string
  event_date: string | null
  event_time: string | null
  day_of_week: number | null
  day_of_week_name: string | null
  is_recurring: number
  price: string | null
  source: string | null
  source_url: string | null
  image_url: string | null
  venue_name: string | null
  venue_address: string | null
  venue_name_raw: string | null
}

export async function getEvents(type?: string, limit = 50, categories?: string): Promise<VenueEvent[]> {
  const params = new URLSearchParams()
  if (type) params.set('type', type)
  if (categories) params.set('categories', categories)
  params.set('limit', String(limit))
  const res = await fetch(`${BASE}/events?${params}`, { headers: authHeaders() })
  if (!res.ok) return []
  const data = await res.json()
  return Array.isArray(data) ? data : data.events || []
}

export interface LunchVenue {
  id: number
  name: string
  cuisine: string | null
  address: string | null
  lat: number | null
  lon: number | null
  rating: number | null
  photo_url: string | null
  lunch_price: number | null
  lunch_time_from: string
  lunch_time_to: string
  lunch_description: string
}

export async function getLunchVenues(): Promise<LunchVenue[]> {
  const res = await fetch(`${BASE}/lunches`, { headers: authHeaders() })
  if (!res.ok) return []
  return res.json()
}

export async function getEventsToday(): Promise<VenueEvent[]> {
  const res = await fetch(`${BASE}/events/today`, { headers: authHeaders() })
  if (!res.ok) return []
  const data = await res.json()
  return data.events || data || []
}

export async function getEventsWeek(): Promise<Record<string, VenueEvent[]>> {
  const res = await fetch(`${BASE}/events/week`, { headers: authHeaders() })
  if (!res.ok) return {}
  return res.json()
}

export async function getCityEvents(limit = 50): Promise<VenueEvent[]> {
  const res = await fetch(`${BASE}/events/city?limit=${limit}`, { headers: authHeaders() })
  if (!res.ok) return []
  const data = await res.json()
  return Array.isArray(data) ? data : data.events || []
}

export interface InterestMeta {
  key: string
  label: string
  icon: string
  count: number
}

export async function getInterests(): Promise<InterestMeta[]> {
  const res = await fetch(`${BASE}/events/interests`, { headers: authHeaders() })
  if (!res.ok) return []
  return res.json()
}

export async function getEventsByInterest(interest: string): Promise<VenueEvent[]> {
  const res = await fetch(`${BASE}/events/by-interest/${interest}`, { headers: authHeaders() })
  if (!res.ok) return []
  return res.json()
}

export async function subscribeVenue(venueId: number): Promise<void> {
  const uid = getTelegramUserId()
  if (!uid) return
  await fetch(`${BASE}/events/subscribe?user_id=${uid}&venue_id=${venueId}`, {
    method: 'POST', headers: authHeaders()
  })
}

export async function unsubscribeVenue(venueId: number): Promise<void> {
  const uid = getTelegramUserId()
  if (!uid) return
  await fetch(`${BASE}/events/unsubscribe?user_id=${uid}&venue_id=${venueId}`, {
    method: 'POST', headers: authHeaders()
  })
}

export async function getVenueEvents(venueId: number): Promise<VenueEvent[]> {
  const res = await fetch(`${BASE}/events?venue_id=${venueId}&limit=10`, { headers: authHeaders() })
  if (!res.ok) return []
  const data = await res.json()
  return Array.isArray(data) ? data : data.events || []
}

export interface WeatherData {
  temperature: number
  weather_code: number
  condition: string // sunny | cloudy | rainy | snowy
  tags: string[]
}

export async function getWeather(): Promise<WeatherData | null> {
  try {
    const res = await fetch(`${BASE}/weather`)
    if (!res.ok) return null
    const data = await res.json()
    if (data.status !== 'ok' || !data.weather) return null
    return data.weather
  } catch {
    return null
  }
}

export async function trackEvent(
  eventName: string,
  payload?: Record<string, unknown>,
): Promise<void> {
  try {
    const body: Record<string, unknown> = { event_name: eventName, ...payload }
    await fetch(`${BASE}/events`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify(body),
    })
  } catch {
    // Fire-and-forget: tracking failure must never break UI
  }
}
