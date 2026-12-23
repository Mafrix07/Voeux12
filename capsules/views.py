import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.crypto import constant_time_compare
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from .emails import send_confirmation
from .models import Capsule, Media
from .schedule import schedule_upcoming, schedule_wakeup
from .serializers import (
    CapsuleCreateSerializer,
    CapsuleStatusSerializer,
    ContributionCreateSerializer,
    RevealedContributionSerializer,
)

logger = logging.getLogger(__name__)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT


class TooLarge(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "L’envoi est trop lourd. Essayez avec une photo plus légère."


class BaseView(APIView):
    throttle_scope = "read"
    cache_control = "no-store"

    def initial(self, request, *args, **kwargs):
        # Avant toute lecture du corps : un envoi démesuré n’est jamais analysé.
        if int(request.META.get("CONTENT_LENGTH") or 0) > settings.MAX_REQUEST_BYTES:
            raise TooLarge()
        super().initial(request, *args, **kwargs)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response.headers.setdefault("Cache-Control", self.cache_control)
        return response


def unlocked_or_403(token):
    """Passage obligé de toute lecture de contenu. L’heure est celle du serveur."""
    capsule = get_object_or_404(Capsule, token=token)
    if not capsule.is_unlocked:
        raise PermissionDenied("Cette capsule est encore scellée. Personne ne peut la lire.")
    return capsule


class GiftThrottle(SimpleRateThrottle):
    """Limite à part, plus stricte, pour les capsules qui écriront à des tiers."""

    scope = "gift"

    def get_cache_key(self, request, view):
        if not isinstance(request.data, dict) or not request.data.get("recipients"):
            return None
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class CapsuleCreateView(BaseView):
    throttle_scope = "create"
    throttle_classes = [ScopedRateThrottle, GiftThrottle]

    def post(self, request):
        serializer = CapsuleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        capsule = serializer.save()
        schedule_wakeup(capsule.unlock_at)  # n’échoue jamais
        return Response(CapsuleStatusSerializer(capsule).data, status=status.HTTP_201_CREATED)


class CapsuleStatusView(BaseView):
    def get(self, request, token):
        capsule = get_object_or_404(Capsule, token=token)
        return Response(CapsuleStatusSerializer(capsule).data)


class ContributionCreateView(BaseView):
    throttle_scope = "contribute"

    def post(self, request, token):
        capsule = get_object_or_404(Capsule, token=token)
        if capsule.is_unlocked:
            raise PermissionDenied("Cette capsule est déjà ouverte, on ne peut plus y écrire.")
        if capsule.contributions.count() >= settings.MAX_MEMBERS_PER_CAPSULE:
            raise Conflict("Cette capsule est pleine.")
        serializer = ContributionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            contribution = serializer.save(capsule=capsule)
        except IntegrityError as exc:
            raise Conflict("Une lettre a déjà été scellée avec cet e-mail.") from exc
        send_confirmation(contribution)  # n’échoue jamais : la lettre est déjà scellée
        return Response(
            {"name": contribution.display_name, "sealed_at": contribution.sealed_at},
            status=status.HTTP_201_CREATED,
        )


class RevealView(BaseView):
    def get(self, request, token):
        capsule = unlocked_or_403(token)
        letters = capsule.contributions.prefetch_related("media")
        return Response({
            "title": capsule.title,
            "intro": capsule.intro,
            "creator_name": capsule.creator_name,
            "created_at": capsule.created_at,
            "unlock_at": capsule.unlock_at,
            "recipients": [r.name for r in capsule.recipients.all()],
            "contributions": RevealedContributionSerializer(
                letters, many=True, context={"capsule": capsule}).data,
        })


class MediaView(BaseView):
    """Sert une photo ou une voix, seulement après l’ouverture. Gère l’en-tête
    Range, sans lequel Safari refuse de lire un son."""

    cache_control = "private, max-age=3600"

    def get(self, request, token, media_id):
        capsule = unlocked_or_403(token)
        media = get_object_or_404(Media, id=media_id, contribution__capsule=capsule)
        size = media.file.size
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
        if match and any(match.groups()):
            first, last = match.groups()
            if first:
                start, end = int(first), min(int(last or size - 1), size - 1)
            else:  # « bytes=-500 » : les 500 derniers octets
                start, end = max(size - int(last), 0), size - 1
            if start > end:
                return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
            with media.file.open("rb") as fh:
                fh.seek(start)
                response = HttpResponse(fh.read(end - start + 1), status=206)
            response["Content-Range"] = f"bytes {start}-{end}/{size}"
        else:
            response = FileResponse(media.file.open("rb"))
        response["Content-Type"] = media.mime
        response["Content-Disposition"] = "inline"
        response["Accept-Ranges"] = "bytes"
        return response


class AnnounceView(BaseView):
    """Appelée par la page d’une capsule qui vient de s’ouvrir : la première
    personne présente fait partir les e-mails, sans attendre le cron.

    Publique sans risque : elle n’envoie rien avant l’heure, ni deux fois."""

    def post(self, request, token):
        capsule = unlocked_or_403(token)
        # Une tentative par capsule toutes les 5 minutes, même si l’envoi échoue.
        if not capsule.notification_sent and cache.add(f"announce:{capsule.pk}", 1, 300):
            try:
                call_command("send_unlock_notifications", capsule=capsule.pk)
            except CommandError:
                logger.exception("Annonce incomplète pour la capsule %s", capsule.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class HealthView(BaseView):
    throttle_classes = []

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return Response({"status": "ok"})


class CronView(BaseView):
    """Déclenche les e-mails du jour J là où l’on ne peut pas lancer de commande.
    Vercel envoie « Authorization: Bearer <CRON_SECRET> »."""

    throttle_classes = []

    def prepare(self):
        schedule_upcoming()

    def get(self, request):
        expected = f"Bearer {settings.CRON_SECRET}"
        if not settings.CRON_SECRET or not constant_time_compare(
                request.headers.get("Authorization", ""), expected):
            raise PermissionDenied()
        self.prepare()
        try:
            call_command("send_unlock_notifications")
        except CommandError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response({"status": "ok"})


class WakeView(CronView):
    """Le réveil à l’heure exacte d’une ouverture. Il ne reprogramme rien :
    sinon chaque réveil en créerait d’autres."""

    def prepare(self):
        pass
