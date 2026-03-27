from pydantic import BaseModel


class RecommendRequest(BaseModel):
    query: str = "посоветуй что поесть"
    lat: float
    lon: float
    user_id: int | None = None
    time_budget: int | None = None
    budget_max: int | None = None
    format: str | None = None  # dine_in, takeaway, delivery
    scenario: str | None = None


class FeedbackRequest(BaseModel):
    venue_id: int
    request_id: int | None = None
    overall: str  # excellent, ok, bad
    accuracy: str  # exact, partial, missed
    choice: str  # option_1, option_2, other, did_not_go


class MenuOptionItemOut(BaseModel):
    name: str
    price: float


class MenuOptionOut(BaseModel):
    role: str
    role_label: str
    items: list[MenuOptionItemOut]
    total_price: float


class VenueCardOut(BaseModel):
    venue_id: int | None = None
    name: str
    address: str | None = None
    cuisine: str | None = None
    avg_check: int | None = None
    distance_km: float | None = None
    eta_minutes: int | None = None
    rating_2gis: float | None = None
    rating_yandex: float | None = None
    relationship_type: str = "new"
    relationship_label: str = "Новое место"
    total_score: float = 0.0
    fit_explanation: str = ""
    fit_bullets: list[str] = []
    menu_options: list[MenuOptionOut] = []
    risk_note: str | None = None
    confidence_level: str = "medium"
    phone: str | None = None
    url_2gis: str | None = None
    url_yandex: str | None = None
    maps_url: str | None = None
    photo: str | None = None


class RecommendResponse(BaseModel):
    cards: list[VenueCardOut]
    response_text: str = ""  # backward compat: formatted text
    venues_count: int = 0
