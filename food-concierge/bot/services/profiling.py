from __future__ import annotations
import logging

logger = logging.getLogger(__name__)

# Progressive profiling questions — asked one at a time after recommendations
PROFILE_QUESTIONS = [
    {
        "field": "spice_tolerance",
        "question": "\U0001f336 \u041a\u0430\u043a \u0442\u044b \u043e\u0442\u043d\u043e\u0441\u0438\u0448\u044c\u0441\u044f \u043a \u043e\u0441\u0442\u0440\u043e\u043c\u0443?",
        "options": [["\U0001fab1 \u041d\u0435 \u043e\u0441\u0442\u0440\u043e\u0435", "\U0001f336 \u0421\u0440\u0435\u0434\u043d\u0435-\u043e\u0441\u0442\u0440\u043e\u0435"], ["\U0001f336\U0001f336 \u041b\u044e\u0431\u043b\u044e \u043e\u0441\u0442\u0440\u043e\u0435"]],
        "map": {"\U0001fab1 \u041d\u0435 \u043e\u0441\u0442\u0440\u043e\u0435": "mild", "\U0001f336 \u0421\u0440\u0435\u0434\u043d\u0435-\u043e\u0441\u0442\u0440\u043e\u0435": "medium", "\U0001f336\U0001f336 \u041b\u044e\u0431\u043b\u044e \u043e\u0441\u0442\u0440\u043e\u0435": "hot"},
    },
    {
        "field": "health_goal",
        "question": "\U0001f3af \u0415\u0441\u0442\u044c \u043b\u0438 \u0446\u0435\u043b\u044c \u043f\u043e \u043f\u0438\u0442\u0430\u043d\u0438\u044e?",
        "options": [["\U0001f4aa \u0411\u043e\u043b\u044c\u0448\u0435 \u0431\u0435\u043b\u043a\u0430", "\U0001f957 \u041c\u0435\u043d\u044c\u0448\u0435 \u0443\u0433\u043b\u0435\u0432\u043e\u0434\u043e\u0432"], ["\u2696\ufe0f \u0421\u0431\u0430\u043b\u0430\u043d\u0441\u0438\u0440\u043e\u0432\u0430\u043d\u043d\u043e", "\U0001f6ab \u041d\u0435\u0442 \u0446\u0435\u043b\u0438"]],
        "map": {"\U0001f4aa \u0411\u043e\u043b\u044c\u0448\u0435 \u0431\u0435\u043b\u043a\u0430": "protein", "\U0001f957 \u041c\u0435\u043d\u044c\u0448\u0435 \u0443\u0433\u043b\u0435\u0432\u043e\u0434\u043e\u0432": "low_carb", "\u2696\ufe0f \u0421\u0431\u0430\u043b\u0430\u043d\u0441\u0438\u0440\u043e\u0432\u0430\u043d\u043d\u043e": "balanced", "\U0001f6ab \u041d\u0435\u0442 \u0446\u0435\u043b\u0438": None},
    },
    {
        "field": "service_pref",
        "question": "\U0001f37d \u041a\u0430\u043a \u0447\u0430\u0449\u0435 \u0445\u043e\u0447\u0435\u0448\u044c \u0435\u0441\u0442\u044c?",
        "options": [["\U0001fa91 \u0412 \u0437\u0430\u0432\u0435\u0434\u0435\u043d\u0438\u0438", "\U0001f4e6 \u0421 \u0441\u043e\u0431\u043e\u0439"], ["\U0001f697 \u0414\u043e\u0441\u0442\u0430\u0432\u043a\u0430", "\U0001f937 \u041f\u043e-\u0440\u0430\u0437\u043d\u043e\u043c\u0443"]],
        "map": {"\U0001fa91 \u0412 \u0437\u0430\u0432\u0435\u0434\u0435\u043d\u0438\u0438": "dine_in", "\U0001f4e6 \u0421 \u0441\u043e\u0431\u043e\u0439": "takeaway", "\U0001f697 \u0414\u043e\u0441\u0442\u0430\u0432\u043a\u0430": "delivery", "\U0001f937 \u041f\u043e-\u0440\u0430\u0437\u043d\u043e\u043c\u0443": None},
    },
]

# Ask a profiling question every N recommendations
QUESTIONS_INTERVAL = 3


def get_next_question(questions_asked: int) -> dict | None:
    """Return the next profiling question to ask, or None if all asked."""
    idx = questions_asked
    if idx >= len(PROFILE_QUESTIONS):
        return None
    return PROFILE_QUESTIONS[idx]


def should_ask_question(questions_asked: int, total_requests: int) -> bool:
    """Check if it's time to ask a profiling question."""
    if questions_asked >= len(PROFILE_QUESTIONS):
        return False
    # Ask after every QUESTIONS_INTERVAL recommendations
    target = (questions_asked + 1) * QUESTIONS_INTERVAL
    return total_requests >= target
