import re
from pydantic import BaseModel, Field, field_validator


VENUE_TYPE_LABELS: dict[str, str] = {
    "restaurant": "Ресторан",
    "cafe": "Кафе",
    "bar": "Бар",
    "fastfood": "Фастфуд",
    "delivery": "Доставка",
    "darkstore": "Даркстор",
    "bakery": "Пекарня",
    "canteen": "Столовая",
    "shop": "Магазин",
    "coffee": "Кофейня",
    "pizzeria": "Пиццерия",
}


def venue_type_label(venue_type: str | None) -> str | None:
    """Translate venue_type to Russian label."""
    if not venue_type:
        return None
    return VENUE_TYPE_LABELS.get(venue_type, venue_type)


class RecommendRequest(BaseModel):
    query: str = "посоветуй что поесть"
    lat: float
    lon: float
    user_id: int | None = None
    time_budget: int | None = None
    budget_max: int | None = None
    format: str | None = None  # dine_in, takeaway, delivery
    scenario: str | None = None


class VenueCombosRequest(BaseModel):
    venue_id: int
    query: str
    budget_max: int | None = None
    user_id: int | None = None


class FeedbackRequest(BaseModel):
    venue_id: int
    request_id: int | None = None
    overall: str  # excellent, ok, bad
    accuracy: str  # exact, partial, missed
    choice: str  # option_1, option_2, other, did_not_go


class MatchedDishOut(BaseModel):
    name: str
    price: int | None = None
    category: str | None = None


class MenuOptionItemOut(BaseModel):
    name: str
    price: float | None = None


class MenuOptionOut(BaseModel):
    role: str
    role_label: str
    items: list[MenuOptionItemOut]
    total_price: float | None = None


class WorkingHoursDay(BaseModel):
    day: str
    hours: str


class DeliverySourceOut(BaseModel):
    type: str        # "own", "chibbis", "yandex_eda"
    url: str | None = None
    note: str | None = None  # "~+20% к ценам ресторана"


class VenueCardOut(BaseModel):
    venue_id: int | None = None
    name: str
    address: str | None = None
    description: str | None = None
    venue_type: str | None = None
    venue_type_label: str | None = None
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
    matched_dishes: list[MatchedDishOut] = []
    avg_price_by_category: int | None = None
    menu_options: list[MenuOptionOut] = []
    risk_note: str | None = None
    confidence_level: str = "medium"
    phone: str | None = None
    url_2gis: str | None = None
    url_yandex: str | None = None
    maps_url: str | None = None
    photo: str | None = None
    is_open_now: bool | None = None
    service_formats: list[str] = []          # ["dine_in", "takeaway", "delivery"]
    delivery_sources: list[DeliverySourceOut] = []  # detailed delivery options


class RecommendResponse(BaseModel):
    cards: list[VenueCardOut]
    response_text: str = ""  # backward compat: formatted text
    venues_count: int = 0
    primary_count: int = 3  # number of cards to show initially
    trace_id: str | None = None
    engine_versions: dict = Field(default_factory=dict)


class AuthPhoneRequest(BaseModel):
    phone: str
    telegram_id: str

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if len(digits) == 11 and digits.startswith("8"):
            digits = "7" + digits[1:]
        if len(digits) == 10:
            digits = "7" + digits
        if len(digits) != 11:
            raise ValueError("Invalid phone number")
        return "+" + digits


class ProfileResponse(BaseModel):
    id: int
    phone: str | None = None
    username: str | None = None
    is_guest: int = 1
    onboarding_done: int = 0
    preferred_cuisines: list[str] = []
    restrictions: list[str] = []
    budget_min: int = 0
    budget_max: int = 2000
    home_address: str | None = None
    home_lat: float | None = None
    home_lon: float | None = None
    work_address: str | None = None
    work_lat: float | None = None
    work_lon: float | None = None
    profile_notes: str | None = None
    consent_terms: int = 0
    consent_data: int = 0
    consent_food_prefs: int = 0
    consent_marketing: int = 0


class ProfileUpdate(BaseModel):
    preferred_cuisines: list[str] | None = None
    restrictions: list[str] | None = None
    budget_max: int | None = None
    home_address: str | None = None
    work_address: str | None = None
    profile_notes: str | None = None
    is_guest: int | None = None
    onboarding_done: int | None = None
    consent_terms: int | None = None
    consent_data: int | None = None
    consent_food_prefs: int | None = None
    consent_marketing: int | None = None


class ParseProfileRequest(BaseModel):
    text: str


class EventRequest(BaseModel):
    event_name: str
    venue_id: int | None = None
    request_id: int | None = None
    payload: dict | None = None


class ParseProfileResponse(BaseModel):
    restrictions: list[str] = []
    cuisines: list[str] = []
    work_address: str | None = None
    home_address: str | None = None
    trusted_venues: list[str] = []
    notes: str | None = None


class ConfigUpdate(BaseModel):
    updates: dict[str, str]


class ReviewQueueItem(BaseModel):
    id: int
    entity_type: str
    entity_id: int | None = None
    severity: str
    issue_type: str
    status: str
    created_at: str
