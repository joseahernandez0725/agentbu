"""Owner-facing strings of the backend, in English and Spanish with equal keys (Requirement 13).

The Rule_Names a refused text carries (``price:currency_sign``, ``offer:discount``, ...) are turned into a plain sentence by their
prefix. The name itself is shown in small type by the page; the sentence never holds the text that was refused.
"""
from __future__ import annotations

from typing import Final

LANGUAGES: Final[tuple[str, ...]] = ("en", "es")
DEFAULT_LANGUAGE: Final = "en"

STRINGS: Final[dict[str, dict[str, str]]] = {
    "en": {
        "rule.empty": "The reply is empty.",
        "rule.too_long": "The reply is too long. Keep it to a few short sentences.",
        "rule.offer": "The reply makes an offer, a discount or promises something free.",
        "rule.promise": "The reply promises a result, a refund or a guarantee.",
        "rule.price": "The reply states or suggests a price.",
        "rule.private": "The reply says something private about the business.",
        "rule.reviewer_detail": "The reply holds a phone, an email or a number that is not the business's public contact.",
        "rule.name": "The reply uses the reviewer's full name. Use the first name only, or none.",
        "rule.number": "The reply has a number that is not one of the business's public facts or the stars.",
        "rule.language_unsupported": "The review is not in English or Spanish. Choose a language or write your own reply.",
        "rule.language_mismatch": "The reply came out in a different language from the review. Try again or choose the language.",
        "rule.slot": "The reply has a blank or a placeholder where a name or a detail should be.",
        "rule.claim": "The reply mentions a website or an email that the business has not made public.",
        "rule.review_failed": "The safety check could not run. Try again in a moment.",
        "rule.review_unavailable": "The safety check is not available. Try again in a moment.",
        "limit": "You have asked for {limit} drafts this hour. Try again in {minutes} minutes. You can still write your own reply.",
        "too_many_open": "Too many drafts are waiting. Approve or delete some first.",
        "conflict": "That reply was already approved.",
        "store_unavailable": "The replies are unavailable right now. Try again in a moment.",
        "not_posted": "Nothing was posted. The approved text is not kept here: copy it now.",
    },
    "es": {
        "rule.empty": "La respuesta está vacía.",
        "rule.too_long": "La respuesta es muy larga. Déjala en unas pocas frases cortas.",
        "rule.offer": "La respuesta hace una oferta, un descuento o promete algo gratis.",
        "rule.promise": "La respuesta promete un resultado, un reembolso o una garantía.",
        "rule.price": "La respuesta dice o sugiere un precio.",
        "rule.private": "La respuesta dice algo privado del negocio.",
        "rule.reviewer_detail": "La respuesta tiene un teléfono, un correo o un número que no es el contacto público del negocio.",
        "rule.name": "La respuesta usa el nombre completo de quien escribió la reseña. Usa solo el primer nombre, o ninguno.",
        "rule.number": "La respuesta tiene un número que no es un dato público del negocio ni las estrellas.",
        "rule.language_unsupported": "La reseña no está en inglés ni en español. Elige un idioma o escribe tu propia respuesta.",
        "rule.language_mismatch": "La respuesta salió en un idioma distinto al de la reseña. Inténtalo de nuevo o elige el idioma.",
        "rule.slot": "La respuesta tiene un espacio en blanco o un marcador donde debería ir un nombre o un dato.",
        "rule.claim": "La respuesta menciona un sitio web o un correo que el negocio no ha hecho público.",
        "rule.review_failed": "No se pudo hacer la revisión de seguridad. Inténtalo de nuevo en un momento.",
        "rule.review_unavailable": "La revisión de seguridad no está disponible. Inténtalo de nuevo en un momento.",
        "limit": "Has pedido {limit} borradores esta hora. Inténtalo de nuevo en {minutes} minutos. Todavía puedes escribir tu propia respuesta.",
        "too_many_open": "Hay demasiados borradores esperando. Aprueba o borra algunos primero.",
        "conflict": "Esa respuesta ya fue aprobada.",
        "store_unavailable": "Las respuestas no están disponibles ahora. Inténtalo de nuevo en un momento.",
        "not_posted": "No se publicó nada. El texto aprobado no se guarda aquí: cópialo ahora.",
    },
}


def language_of(language: str | None) -> str:
    """``en`` or ``es``; anything else is English."""
    return language if language in LANGUAGES else DEFAULT_LANGUAGE


def text(language: str | None, key: str, **values: object) -> str:
    """The string of ``key`` in ``language``, with ``{name}`` fields filled. An unknown key is a programming error."""
    return STRINGS[language_of(language)][key].format(**values)


def rule_text(language: str | None, rule: str) -> str:
    """The sentence for a Rule_Name (``offer:discount`` -> the ``rule.offer`` sentence)."""
    return text(language, f"rule.{rule.split(':', 1)[0]}")


__all__ = ["DEFAULT_LANGUAGE", "LANGUAGES", "STRINGS", "language_of", "rule_text", "text"]
