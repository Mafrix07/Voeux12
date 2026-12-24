import re
from datetime import timedelta
from zoneinfo import available_timezones

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .models import MAX_ANSWER, Capsule, Contribution, Media, Recipient, User, one_year_from_now
from .uploads import clean_audio, clean_photo


class HoneypotMixin(serializers.Serializer):
    """Champ invisible : une personne le laisse vide, un robot le remplit."""

    website = serializers.CharField(required=False, allow_blank=True, write_only=True)

    def validate_website(self, value):
        if value:
            raise serializers.ValidationError("Envoi refusé.")
        return value


def single_line(value):
    return " ".join(value.split())


class RecipientSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=60)
    email = serializers.EmailField(max_length=254)

    validate_name = staticmethod(single_line)

    def validate_email(self, value):
        return value.lower()


LINK = re.compile(r"://|www\.|\w\.\w{2,}/", re.IGNORECASE)


class CapsuleCreateSerializer(HoneypotMixin):
    title = serializers.CharField(max_length=80)
    intro = serializers.CharField(max_length=600, required=False, allow_blank=True, default="")
    unlock_at = serializers.DateTimeField(required=False)
    time_zone = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    creator_name = serializers.CharField(max_length=60)
    creator_email = serializers.EmailField(max_length=254)

    recipients = RecipientSerializer(many=True, required=False, default=list)

    validate_title = staticmethod(single_line)
    validate_creator_name = staticmethod(single_line)

    def validate_unlock_at(self, value):
        now = timezone.now()
        # Le jour même est permis, à la minute près. Deux minutes, pour au moins
        # avoir le temps d’ouvrir la page où l’on écrit.
        if value < now + timedelta(minutes=2):
            raise serializers.ValidationError(
                "Choisissez un moment à venir, au moins deux minutes après maintenant.")
        if value > now + timedelta(days=366 * 10):
            raise serializers.ValidationError("Choisissez une date dans les dix ans.")
        return value

    def validate_time_zone(self, value):
        """Un fuseau inconnu ne doit pas empêcher de créer : on prend celui du site."""
        return value if value in available_timezones() else ""

    def validate_recipients(self, value):
        if len(value) > settings.MAX_RECIPIENTS_PER_CAPSULE:
            raise serializers.ValidationError(
                f"Une capsule s’offre à {settings.MAX_RECIPIENTS_PER_CAPSULE} personnes au plus.")
        if len({r["email"] for r in value}) < len(value):
            raise serializers.ValidationError("Le même e-mail apparaît deux fois.")
        return value

    def validate(self, data):
        # Ces textes partiront par e-mail à des gens qui n’ont rien demandé :
        # pas de lien dedans, sinon l’app servirait à envoyer de la publicité.
        if data["recipients"]:
            texts = [data["title"], data["creator_name"], *(r["name"] for r in data["recipients"])]
            if any(LINK.search(text) for text in texts):
                raise serializers.ValidationError("Les noms ne peuvent pas contenir de lien.")
        return data

    @transaction.atomic
    def create(self, data):
        capsule = Capsule.objects.create(
            title=data["title"],
            intro=data["intro"],
            unlock_at=data.get("unlock_at") or one_year_from_now(),
            time_zone=data["time_zone"],
            creator=User.objects.for_email(data["creator_email"], data["creator_name"]),
            creator_name=data["creator_name"],
        )
        Recipient.objects.bulk_create(Recipient(capsule=capsule, **r) for r in data["recipients"])
        return capsule


class CapsuleStatusSerializer(serializers.ModelSerializer):
    """Ce que tout le monde peut voir avant l’ouverture : jamais un texte, jamais
    un e-mail, et pas même l’existence d’une photo."""

    members = serializers.SerializerMethodField()
    recipients = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)
    server_now = serializers.SerializerMethodField()

    class Meta:
        model = Capsule
        fields = ["token", "title", "intro", "creator_name", "created_at", "unlock_at",
                  "is_unlocked", "server_now", "members", "recipients"]

    def get_server_now(self, obj):
        return timezone.now()

    def get_members(self, obj):
        rows = obj.contributions.values_list("display_name", "sealed_at")
        return [{"name": name, "sealed_at": sealed_at} for name, sealed_at in rows]


class AnswerField(serializers.CharField):
    """Un formulaire envoie chaque retour à la ligne sous la forme de deux
    caractères : on n’en compte qu’un, comme la page où l’on écrit."""

    def to_internal_value(self, data):
        if isinstance(data, str):
            data = data.replace("\r\n", "\n")
        return super().to_internal_value(data)


class ContributionCreateSerializer(HoneypotMixin):
    name = serializers.CharField(max_length=60)
    email = serializers.EmailField(max_length=254)
    q1 = AnswerField(max_length=MAX_ANSWER, required=False, allow_blank=True, default="")
    q2 = AnswerField(max_length=MAX_ANSWER, required=False, allow_blank=True, default="")
    q3 = AnswerField(max_length=MAX_ANSWER, required=False, allow_blank=True, default="")
    photo = serializers.FileField(required=False)
    audio = serializers.FileField(required=False)
    audio_duration = serializers.IntegerField(
        required=False, min_value=1, max_value=settings.MAX_AUDIO_SECONDS)

    validate_name = staticmethod(single_line)

    def validate_photo(self, value):
        return clean_photo(value)

    def validate_audio(self, value):
        return clean_audio(value)

    def validate(self, data):
        if not (data["q1"] or data["q2"] or data["q3"]):
            raise serializers.ValidationError("Écrivez au moins une réponse avant de sceller.")
        return data

    def create(self, data):
        """Tout ou rien. Lève IntegrityError si cette personne a déjà scellé."""
        saved = []
        try:
            with transaction.atomic():
                contribution = Contribution.objects.create(
                    capsule=data["capsule"],
                    user=User.objects.for_email(data["email"], data["name"]),
                    display_name=data["name"],
                    q1=data["q1"], q2=data["q2"], q3=data["q3"],
                )
                for kind in Media.Kind.values:
                    if kind not in data:
                        continue
                    content, mime = data[kind]
                    media = Media(
                        contribution=contribution, kind=kind, mime=mime, size=content.size,
                        duration=data.get("audio_duration") if kind == "audio" else None,
                    )
                    media.file.save(content.name, content, save=False)
                    saved.append(media.file)
                    media.save()
        except Exception:
            for file in saved:  # la base est revenue en arrière, le disque doit suivre
                file.storage.delete(file.name)
            raise
        return contribution


class RevealedContributionSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name")
    media = serializers.SerializerMethodField()

    class Meta:
        model = Contribution
        fields = ["name", "sealed_at", "q1", "q2", "q3", "media"]

    def get_media(self, obj):
        token = self.context["capsule"].token
        return [
            {"kind": m.kind, "duration": m.duration, "url": f"/api/capsules/{token}/media/{m.id}/"}
            for m in obj.media.all()
        ]


