"""Réveille l'app à la minute exacte où une capsule s'ouvre.

Le cron gratuit de Vercel ne passe qu'une fois par jour, et interroger la base
chaque minute épuiserait le quota gratuit de Neon. QStash (Upstash) appelle donc
/api/cron/wake/ une seule fois, à l'heure voulue. Il ne reçoit que cette heure :
ni le lien de la capsule, ni un nom, ni une adresse.

Sans QSTASH_TOKEN, rien ne change : le cron et la page de la capsule suffisent.
"""
import logging
import math
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import Capsule

logger = logging.getLogger(__name__)

# Le cron quotidien de Vercel peut glisser d'une heure : 26 h couvrent tout l'écart
# entre deux passages, et restent loin des 7 jours permis par la formule gratuite.
HORIZON = timedelta(hours=26)
MARGIN = 5  # secondes : une horloge en avance ne doit pas nous réveiller trop tôt


def schedule_wakeup(unlock_at):
    """Programme un réveil si l'ouverture est proche. N'échoue jamais."""
    if not (settings.QSTASH_TOKEN and settings.CRON_SECRET):
        return False
    if unlock_at > timezone.now() + HORIZON:
        return False  # le cron quotidien s'en chargera la veille
    moment = math.ceil(unlock_at.timestamp()) + MARGIN
    request = urllib.request.Request(
        f"{settings.QSTASH_URL}/v2/publish/{settings.SITE_URL}/api/cron/wake/",
        data=b"", method="POST", headers={
            "Authorization": f"Bearer {settings.QSTASH_TOKEN}",
            "User-Agent": "voeux12/1.0",
            "Upstash-Method": "GET",
            "Upstash-Not-Before": str(moment),
            "Upstash-Deduplication-Id": f"voeux12-{moment}",
            "Upstash-Forward-Authorization": f"Bearer {settings.CRON_SECRET}",
            "Upstash-Redact-Fields": "header[Authorization]",
        })
    try:
        with urllib.request.urlopen(request, timeout=5):
            return True
    except (OSError, ValueError):
        logger.exception("Réveil non programmé : l'e-mail partira au prochain passage du cron.")
        return False


def schedule_upcoming():
    """Programme toutes les ouvertures d'ici au prochain passage du cron."""
    now = timezone.now()
    moments = (Capsule.objects.filter(unlock_at__gt=now, unlock_at__lte=now + HORIZON)
               .order_by("unlock_at").values_list("unlock_at", flat=True).distinct())
    return sum(schedule_wakeup(moment) for moment in moments)
