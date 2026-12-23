"""Les e-mails de Vœux12 : la confirmation après le scellement, et le jour J."""
import hashlib
import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)

# Une adresse n'est pas vérifiée : personne ne doit pouvoir s'en servir pour inonder
# quelqu'un, ni pour lui faire lire un lien glissé dans un prénom ou un titre.
MAX_CONFIRMATIONS_PER_HOUR = 10
LINK = re.compile(r"://|www\.|\w\.\w{2,}", re.IGNORECASE)


def is_configured():
    """Faux en production si les messages ne feraient que s'afficher dans le journal."""
    return settings.DEBUG or not settings.EMAIL_BACKEND.endswith("console.EmailBackend")


def without_link(text, fallback):
    return fallback if LINK.search(text) else text


def join_names(names):
    """« Maman », « Maman et Papa », « Maman, Papa et Zoé »."""
    *first, last = names
    return f"{', '.join(first)} et {last}" if first else last


def deliver(kind, subject, to, capsule, context, connection=None):
    """Compose et envoie un message. Lève une exception si l'envoi échoue."""
    context = {
        "capsule": capsule,
        "title": without_link(capsule.title, "Votre capsule"),
        "creator": without_link(capsule.creator_name, "Quelqu’un"),
        "url": f"{settings.SITE_URL}/?c={capsule.token}",
        "site_url": settings.SITE_URL,
        **context,
    }
    message = EmailMultiAlternatives(
        subject=subject.format(**context),
        body=render_to_string(f"emails/{kind}.txt", context),
        to=[to],
        connection=connection,
    )
    message.attach_alternative(render_to_string(f"emails/{kind}.html", context), "text/html")
    message.send()


def send_confirmation(contribution):
    """Rassure la personne qui vient de sceller sa lettre.

    La lettre est déjà enregistrée : un problème d'e-mail se note dans le journal
    et ne doit jamais remonter jusqu'à elle.
    """
    try:
        capsule, email = contribution.capsule, contribution.user.email
        recipients = list(capsule.recipients.all())
        # Une capsule offerte reste une surprise, même si quelqu'un a signé une
        # lettre avec l'adresse de la personne à qui elle est destinée.
        if any(r.email.lower() == email.lower() for r in recipients):
            return False
        if not is_configured():
            logger.warning("E-mails non configurés : confirmation non envoyée.")
            return False
        key = "confirm:" + hashlib.sha256(email.encode()).hexdigest()
        count = cache.get(key, 0)
        if count >= MAX_CONFIRMATIONS_PER_HOUR:
            logger.warning("Trop de confirmations pour une même adresse, envoi ignoré.")
            return False
        cache.set(key, count + 1, 3600)
        deliver("sealed", "{name}, votre mot est en sécurité", email, capsule, {
            "name": without_link(contribution.display_name, "Bonjour"),
            "gift_for": join_names(
                [without_link(r.name, "votre proche") for r in recipients]) if recipients else "",
            "is_creator": contribution.user_id == capsule.creator_id,
        })
        return True
    except Exception:
        logger.exception("Confirmation non envoyée pour la lettre %s", contribution.pk)
        return False
