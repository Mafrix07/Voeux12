import secrets
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


def new_token():
    """192 bits d’aléa cryptographique : un lien ne se devine pas."""
    return secrets.token_urlsafe(24)


def one_year_from_now():
    now = timezone.localtime()
    try:
        return now.replace(year=now.year + 1)
    except ValueError:  # 29 février
        return now.replace(year=now.year + 1, day=28)


def media_path(instance, filename):
    """Le nom d’origine est ignoré : il peut contenir des informations privées."""
    ext = {"image/jpeg": "jpg", "audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a"}
    return f"{instance.contribution.capsule_id}/{instance.id}.{ext[instance.mime]}"


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)  # None : compte sans mot de passe
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        return self.create_user(email, password, is_staff=True, is_superuser=True, **extra)

    def for_email(self, email, name):
        """Retrouve ou crée une personne. Un nom existant n’est jamais écrasé :
        l’e-mail n’est pas vérifié, n’importe qui pourrait sinon le changer."""
        return self.get_or_create(
            email=email.strip().lower(), defaults={"name": name, "password": "!"}
        )[0]


class User(AbstractBaseUser, PermissionsMixin):
    """Une personne, reconnue par son e-mail. Seuls les admins ont un mot de passe."""

    email = models.EmailField("e-mail", unique=True)
    name = models.CharField("prénom", max_length=60, blank=True)
    is_staff = models.BooleanField("accès à l’admin", default=False)
    is_active = models.BooleanField("actif", default=True)
    created_at = models.DateTimeField("créé le", auto_now_add=True)

    objects = UserManager()
    USERNAME_FIELD = "email"

    class Meta:
        verbose_name = "personne"

    def __str__(self):
        return self.email


class Capsule(models.Model):
    token = models.CharField(max_length=43, unique=True, default=new_token, editable=False)
    title = models.CharField("titre", max_length=80)
    intro = models.TextField("mot d’introduction", max_length=600, blank=True)
    creator = models.ForeignKey(User, on_delete=models.PROTECT, related_name="capsules",
                                verbose_name="créée par")
    creator_name = models.CharField("prénom du créateur", max_length=60)
    unlock_at = models.DateTimeField("s’ouvre le", default=one_year_from_now, db_index=True)
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    creator_notified_at = models.DateTimeField("créateur prévenu le", null=True, editable=False)
    # Vrai quand tout le monde a reçu l'e-mail d'ouverture. db_default : l'ancienne
    # version de l'app doit pouvoir créer des capsules pendant un déploiement.
    notification_sent = models.BooleanField("ouverture annoncée", default=False, db_default=False,
                                            editable=False)

    # Fuseau de la personne qui a choisi l'heure, par exemple « Africa/Lome ». Vide :
    # celui du site. Il ne sert qu'à écrire les dates dans les e-mails.
    time_zone = models.CharField("fuseau horaire", max_length=64, blank=True, default="",
                                 db_default="", editable=False)

    class Meta:
        verbose_name = "capsule"

    def __str__(self):
        return self.title

    @property
    def tzinfo(self):
        try:
            return ZoneInfo(self.time_zone) if self.time_zone else timezone.get_default_timezone()
        except (ValueError, OSError, ZoneInfoNotFoundError):
            return timezone.get_default_timezone()

    @property
    def is_unlocked(self):
        """La seule règle d’ouverture de toute l’application."""
        return timezone.now() >= self.unlock_at


class Recipient(models.Model):
    """Une personne à qui la capsule est offerte. Elle n’a rien à écrire et ne
    reçoit qu’un seul e-mail, le jour de l’ouverture."""

    capsule = models.ForeignKey(Capsule, on_delete=models.CASCADE, related_name="recipients")
    name = models.CharField("prénom", max_length=60)
    email = models.EmailField("e-mail")
    notified_at = models.DateTimeField("prévenu le", null=True, editable=False)

    class Meta:
        verbose_name = "destinataire"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["capsule", "email"], name="one_gift_per_email"),
        ]

    def __str__(self):
        return f"{self.name}, {self.capsule}"


MAX_ANSWER = 10000  # le même nombre que dans write.js


class Contribution(models.Model):
    capsule = models.ForeignKey(Capsule, on_delete=models.CASCADE, related_name="contributions")
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="contributions",
                             verbose_name="personne")
    display_name = models.CharField("prénom", max_length=60)
    q1 = models.TextField("défi ou peur", max_length=MAX_ANSWER, blank=True)
    q2 = models.TextField("fierté", max_length=MAX_ANSWER, blank=True)
    q3 = models.TextField("un mot pour nous", max_length=MAX_ANSWER, blank=True)
    sealed_at = models.DateTimeField("scellée le", auto_now_add=True)
    notified_at = models.DateTimeField("prévenu le", null=True, editable=False)

    class Meta:
        verbose_name = "contribution"
        ordering = ["sealed_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["capsule", "user"], name="one_letter_per_person"),
        ]

    def __str__(self):
        return f"{self.display_name} dans {self.capsule}"


class Media(models.Model):
    class Kind(models.TextChoices):
        PHOTO = "photo", "Photo"
        AUDIO = "audio", "Note vocale"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    contribution = models.ForeignKey(Contribution, on_delete=models.CASCADE, related_name="media")
    kind = models.CharField("type", max_length=5, choices=Kind)
    file = models.FileField("fichier", upload_to=media_path)
    mime = models.CharField(max_length=20)
    size = models.PositiveIntegerField("octets")
    duration = models.PositiveSmallIntegerField("secondes", null=True, blank=True)

    class Meta:
        verbose_name = "média"
        constraints = [
            models.UniqueConstraint(fields=["contribution", "kind"], name="one_media_per_kind"),
        ]


class StoredFile(models.Model):
    """Contenu d’un média quand MEDIA_STORAGE=database (voir storage.py)."""

    name = models.CharField(max_length=255, primary_key=True)
    content = models.BinaryField()
