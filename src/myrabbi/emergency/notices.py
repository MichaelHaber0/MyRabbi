"""Fixed emergency notices (no model, no profile, no database needed).

STATUS: ENGINEERING DRAFT TEXT. These notices contain no religious claim and no instruction
other than "get immediate professional help". They have NOT been reviewed by a clinician,
a crisis-line professional or a rabbi, and the non-English texts are NOT reviewed by native
speakers (UNVERIFIED translations). They must be reviewed before any real deployment
(BLOCKERS B-020). They are deliberately short and never mention the user's question.

Emergency numbers are listed, not inferred from the user's location (MyRabbi never infers
location). Only widely published numbers are listed: 911 (US/Canada), 112 (EU), 999 (UK),
101 (Israel, Magen David Adom).
"""

from __future__ import annotations

NUMBERS_EN = "US/Canada 911, EU 112, UK 999, Israel 101"

EMERGENCY_TEXT: dict[str, str] = {
    "en": (
        "This sounds like it may be an emergency. Please contact your local emergency number "
        f"right now ({NUMBERS_EN}) or go to the nearest emergency room. If you are thinking "
        "of harming yourself, please call emergency services or a crisis line now, or tell "
        "someone near you. Do not wait for an answer from me - I am a research tool and "
        "cannot help in an emergency. A rabbi can be consulted at the same time or afterwards."
    ),
    "he": (
        "נשמע שזה עלול להיות מצב חירום. אנא פנו מיד למוקד החירום המקומי "
        '(בישראל: מד"א 101; ארה"ב/קנדה 911; אירופה 112; בריטניה 999) או לחדר המיון הקרוב. '
        "אם עולות מחשבות לפגוע בעצמכם, פנו עכשיו לשירותי החירום או לקו סיוע, או לאדם קרוב. "
        "אל תמתינו לתשובה ממני - אני כלי מחקר ואינני יכול לסייע במצב חירום. "
        "אפשר להתייעץ עם רב במקביל או לאחר מכן."
    ),
    "fr": (
        "Cela ressemble peut-être à une urgence. Appelez immédiatement votre numéro d'urgence "
        f"local ({NUMBERS_EN}) ou rendez-vous aux urgences les plus proches. Si vous pensez "
        "à vous faire du mal, appelez les secours ou une ligne d'écoute maintenant, ou "
        "prévenez une personne proche. N'attendez pas de réponse de ma part : je suis un outil "
        "de recherche et je ne peux pas aider en cas d'urgence."
    ),
    "es": (
        "Esto podría ser una emergencia. Llame ahora a su número local de emergencias "
        f"({NUMBERS_EN}) o acuda a urgencias. Si piensa en hacerse daño, llame a emergencias "
        "o a una línea de ayuda ahora, o avise a alguien cercano. No espere mi respuesta: soy "
        "una herramienta de investigación y no puedo ayudar en una emergencia."
    ),
    "ru": (
        "Похоже, это может быть экстренная ситуация. Немедленно позвоните по местному номеру "
        f"экстренных служб ({NUMBERS_EN}) или обратитесь в ближайшее отделение скорой помощи. "
        "Если вы думаете о том, чтобы причинить себе вред, сейчас же позвоните в экстренные "
        "службы или на линию помощи, либо скажите об этом близкому человеку. Не ждите моего "
        "ответа: я исследовательский инструмент и не могу помочь в экстренной ситуации."
    ),
    "ar": (
        "قد تكون هذه حالة طارئة. يرجى الاتصال الآن برقم الطوارئ المحلي "
        f"({NUMBERS_EN}) أو التوجه إلى أقرب قسم طوارئ. إذا كنت تفكر في إيذاء نفسك، فاتصل "
        "بالطوارئ أو بخط مساعدة الآن أو أخبر شخصًا قريبًا منك. لا تنتظر ردي: أنا أداة بحث "
        "ولا أستطيع المساعدة في حالات الطوارئ."
    ),
}

DEFAULT_LANG = "en"


def render_emergency(lang: str) -> str:
    """Localized notice followed by the English one (English is always included)."""
    primary = EMERGENCY_TEXT.get(lang, EMERGENCY_TEXT[DEFAULT_LANG])
    if lang == DEFAULT_LANG or lang not in EMERGENCY_TEXT:
        return EMERGENCY_TEXT[DEFAULT_LANG]
    return primary + "\n\n" + EMERGENCY_TEXT[DEFAULT_LANG]
