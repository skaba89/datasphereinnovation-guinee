"""Contact-request validation shared by the REC application and the PROD contact service."""
import re

NEEDS = {"Demande de démonstration", "Mission en régie", "Projet au forfait",
         "Plateforme Analytics / BI", "Transformation numérique", "Data & IA", "Partenariat",
         "Conseil & expertise", "Contrôle de gestion & finance", "Audit & contrôle interne",
         "Avant-vente & appels d’offres", "Candidature spontanée", "Cybersécurité & résilience",
         "Demande de devis", "Formation", "Autre demande"}
SIZES = {"nom": 120, "org": 180, "email": 254, "besoin": 80, "solution": 160, "message": 4000}
OPTIONAL = {"solution", "telephone"}
PHONE = re.compile(r"\+?[0-9][0-9 ().-]{5,28}")
# Request types offered on the public website (issue #156). REC keeps the full internal list.
PUBLIC_NEEDS = {"Demande de devis", "Demande de démonstration", "Partenariat", "Conseil & expertise", "Formation", "Autre demande"}


def validate(payload, needs=None, demo_requires_solution=True):
    if not isinstance(payload, dict) or payload.get("website"):
        raise ValueError("Demande invalide.")
    allowed = set(SIZES) | {"website", "consent", "language", "telephone"}
    if set(payload) - allowed or payload.get("consent") is not True:
        raise ValueError("Veuillez confirmer la notice de confidentialité.")
    if payload.get('language','fr') not in ('fr','en'):
        raise ValueError('Langue invalide.')
    values = {}
    for key, maximum in SIZES.items():
        value = payload.get(key, "")
        if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
            raise ValueError("Champ invalide : " + key)
        values[key] = value.strip()
        if key not in OPTIONAL and not values[key]:
            raise ValueError("Champ obligatoire : " + key)
    phone = payload.get("telephone", "")
    if not isinstance(phone, str) or len(phone) > 30 or (phone.strip() and not PHONE.fullmatch(phone.strip())):
        raise ValueError("Numéro de téléphone invalide.")
    values["telephone"] = phone.strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", values["email"]):
        raise ValueError("Adresse e-mail invalide.")
    if values["besoin"] not in (NEEDS if needs is None else needs):
        raise ValueError("Type de demande invalide.")
    if demo_requires_solution and values["besoin"] == "Demande de démonstration" and not values["solution"]:
        raise ValueError("Sélectionnez une solution.")
    # REC: a solution only makes sense for a demonstration. Public form: the same field carries the free subject.
    if demo_requires_solution and values["besoin"] != "Demande de démonstration":
        values["solution"] = ""
    return values


# Four-field public form (V362). Opt-in on the contact service only; REC and the full form are unchanged.
# 3000 characters: an accented message still fits the 8 KB request limit.
SHORT_SIZES = {"org": 180, "email": 254, "sujet": 160, "message": 3000}
SHORT_ERRORS = {
    "fr": {"invalid": "Demande invalide.", "org": "Indiquez votre organisation.", "email": "Indiquez une adresse e-mail valide.",
           "sujet": "Indiquez le sujet de votre demande.", "message": "Écrivez votre message."},
    "en": {"invalid": "Invalid request.", "org": "Enter your organisation.", "email": "Enter a valid email address.",
           "sujet": "Enter the subject of your request.", "message": "Write your message."}}


def validate_short(payload):
    """Organisation, email, subject and message. No name and no consent box: neither is invented here."""
    language = payload.get("language") if isinstance(payload, dict) else None
    errors = SHORT_ERRORS["en" if language == "en" else "fr"]
    if not isinstance(payload, dict) or payload.get("website") or language not in ("fr", "en") \
            or set(payload) - set(SHORT_SIZES) - {"website", "language"}:
        raise ValueError(errors["invalid"])
    given = {}
    for key, maximum in SHORT_SIZES.items():
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > maximum or "\x00" in value:
            raise ValueError(errors[key])
        given[key] = value.strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", given["email"]):
        raise ValueError(errors["email"])
    # Same record as the full form: the free subject is already carried by "solution".
    return {"nom": "", "org": given["org"], "email": given["email"], "besoin": "Autre demande",
            "solution": given["sujet"], "message": given["message"], "telephone": ""}
