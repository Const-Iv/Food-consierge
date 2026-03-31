const API_BASE = import.meta.env.VITE_API_URL || ''

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) throw new Error(`API ${res.status}: ${res.statusText}`)
  return res.json()
}

export async function getRecommendations({ query, lat, lon, budgetMax, userId }) {
  return request('/api/recommend', {
    method: 'POST',
    body: JSON.stringify({
      query: query || 'посоветуй что поесть',
      lat,
      lon,
      budget_max: budgetMax,
      user_id: userId,
    }),
  })
}

export async function getVenue(venueId) {
  return request(`/api/venues/${venueId}`)
}

export async function submitFeedback(data) {
  return request('/api/feedback', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export async function submitSurvey(data) {
  return request('/api/survey/submit', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}
