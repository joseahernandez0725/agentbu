"""Every sentence SupportBu writes itself, in English and Spanish (one table per language, the same keys and placeholders).

The Fixed_Sentence for a price is the base's (``agentbu.tools.prices.fixed_sentence``) and is not repeated here. A test checks the keys,
the placeholders, and that no sentence here is Price_Shaped_Text. Nothing here names an industry: the job samples of the demo are
small household repairs written as plain words.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

Language = str  # "en" or "es"
LANGUAGES: tuple[str, ...] = ("en", "es")

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        # Answers
        "unknown": "I don't know that. The owner can tell you.",
        "closing": "Thank you. I passed your request to the owner, who will contact you.",
        "not_sent": "I'm sorry, I could not pass your request on right now. Please contact the business directly{contact}.",
        "wrapup": "Thank you for writing. To get a quote, please contact the business directly{contact}.",
        "contact_suffix": ": {contact}",
        "limited": "I can't take more requests from here right now. Please contact the business directly{contact}.",
        "nothing_public": "{name} has not published its details here yet, but I can pass a quote request to the owner.",
        "greeting": "Hi, I'm the assistant of {name}. I can tell you what the business has made public and pass a quote request to the owner.",
        "offer_quote": "If you like, I can take the details for the owner.",
        # Questions for the quote, one at a time
        "ask_job": "What is the job you need done?",
        "ask_area": "In which city or neighbourhood is it?",
        "ask_area_again": "Just the city or neighbourhood, please, not the street address.",
        "ask_when": "When would you like it done?",
        "ask_name": "What is your name?",
        "ask_contact": "What phone number or email should the owner use to reach you?",
        # Notice shown before the first message
        "notice": "What you write here goes to the owner of this business only: the job, the area, when, your name and a phone or email. It is used to prepare your quote.",
        "notice_demo": "This is a demo: nothing you tap is saved and no AI is used. Enter the access code to try it live, and use made-up contact details.",
        "notice_retention": "Requests made here are deleted after 24 hours.",
        # Demo menu and script
        "demo_banner": "Demo: nothing you tap is saved and no AI is used. Enter the access code to try it live.",
        "menu_services": "What do you do?",
        "menu_hours": "When are you open?",
        "menu_contact": "How can I contact you?",
        "menu_price": "How much does it cost?",
        "menu_quote": "I'd like a quote",
        "list_services": "Services: {items}",
        "list_hours": "Hours: {items}",
        "list_areas": "Areas served: {items}",
        "list_contact": "Contact: {items}",
        "sample_job_1": "A leaking kitchen faucet",
        "sample_job_2": "A door that sticks",
        "sample_job_3": "A cracked bathroom tile",
        "sample_area_1": "Maple Hill",
        "sample_area_2": "Riverside",
        "sample_area_3": "Oak Park",
        "sample_when_1": "This week",
        "sample_when_2": "Next week",
        "sample_when_3": "No rush",
        "sample_name": "Alex Sample",
        "sample_contact": "alex@example.com",
        "preview_title": "What the owner would see:",
        "demo_done": "In the live version, this request would now be in the owner's list.",
    },
    "es": {
        "unknown": "Eso no lo sé. El dueño te lo puede decir.",
        "closing": "Gracias. Le pasé tu solicitud al dueño, quien te contactará.",
        "not_sent": "Lo siento, no pude pasar tu solicitud en este momento. Por favor contacta al negocio directamente{contact}.",
        "wrapup": "Gracias por escribir. Para recibir una cotización, contacta al negocio directamente{contact}.",
        "contact_suffix": ": {contact}",
        "limited": "Por ahora no puedo recibir más solicitudes desde aquí. Por favor contacta al negocio directamente{contact}.",
        "nothing_public": "{name} todavía no ha publicado sus datos aquí, pero puedo pasarle una solicitud de cotización al dueño.",
        "greeting": "Hola, soy el asistente de {name}. Puedo decirte lo que el negocio ha hecho público y pasarle una solicitud de cotización al dueño.",
        "offer_quote": "Si quieres, tomo los datos para el dueño.",
        "ask_job": "¿Qué trabajo necesitas?",
        "ask_area": "¿En qué ciudad o barrio es?",
        "ask_area_again": "Solo la ciudad o el barrio, por favor, no la dirección.",
        "ask_when": "¿Para cuándo lo necesitas?",
        "ask_name": "¿Cómo te llamas?",
        "ask_contact": "¿A qué teléfono o correo te puede escribir el dueño?",
        "notice": "Lo que escribas aquí le llega solo al dueño de este negocio: el trabajo, la zona, cuándo, tu nombre y un teléfono o correo. Se usa para preparar tu cotización.",
        "notice_demo": "Esto es una demostración: nada de lo que toques se guarda y no se usa IA. Escribe el código de acceso para probarlo en vivo, y usa datos de contacto inventados.",
        "notice_retention": "Las solicitudes hechas aquí se borran a las 24 horas.",
        "demo_banner": "Demostración: nada de lo que toques se guarda y no se usa IA. Escribe el código de acceso para probarlo en vivo.",
        "menu_services": "¿Qué hacen?",
        "menu_hours": "¿Cuándo atienden?",
        "menu_contact": "¿Cómo los contacto?",
        "menu_price": "¿Cuánto cuesta?",
        "menu_quote": "Quiero una cotización",
        "list_services": "Servicios: {items}",
        "list_hours": "Horario: {items}",
        "list_areas": "Zonas de servicio: {items}",
        "list_contact": "Contacto: {items}",
        "sample_job_1": "Una llave de cocina que gotea",
        "sample_job_2": "Una puerta que se atora",
        "sample_job_3": "Un azulejo roto en el baño",
        "sample_area_1": "Maple Hill",
        "sample_area_2": "Riverside",
        "sample_area_3": "Oak Park",
        "sample_when_1": "Esta semana",
        "sample_when_2": "La próxima semana",
        "sample_when_3": "Sin prisa",
        "sample_name": "Alex Ejemplo",
        "sample_contact": "alex@example.com",
        "preview_title": "Lo que vería el dueño:",
        "demo_done": "En la versión en vivo, esta solicitud ya estaría en la lista del dueño.",
    },
}


def language_of(value: str | None) -> str:
    """``value`` when it is one of the two languages, else English."""
    return value if value in LANGUAGES else "en"


def text(language: str, key: str, **values: object) -> str:
    """The sentence ``key`` in ``language`` (English for any other), with its placeholders filled."""
    table: Mapping[str, str] = STRINGS[language_of(language)]
    return table[key].format(**values) if values else table[key]


def contact_suffix(language: str, contact: str) -> str:
    """``": (555) ..."`` when the business has a public contact, else nothing."""
    return text(language, "contact_suffix", contact=contact) if contact else ""


BILINGUAL_SEPARATOR = " / "


def in_language(item: str, language: str) -> str:
    """One public fact in ``language``. A fact written "English / Spanish" (exactly one separator, both halves non-empty) gives its
    English half for ``en`` and its Spanish half for ``es``; any other fact is returned unchanged."""
    parts = item.split(BILINGUAL_SEPARATOR)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        return item
    return (parts[1] if language_of(language) == "es" else parts[0]).strip()


def facts_in_language(items: Iterable[str], language: str) -> list[str]:
    """``in_language`` over a list of facts, in order."""
    return [in_language(item, language) for item in items]


__all__ = ["BILINGUAL_SEPARATOR", "LANGUAGES", "STRINGS", "contact_suffix", "facts_in_language", "in_language", "language_of", "text"]
