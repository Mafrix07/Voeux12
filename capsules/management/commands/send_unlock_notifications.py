"""Prévient chaque participant que sa capsule vient de s'ouvrir.

À lancer par cron toutes les 10 minutes. Sans danger si deux exécutions se
chevauchent : chaque destinataire est verrouillé en base pendant l'envoi puis
marqué comme prévenu. Un échec est retenté au passage suivant, pendant 7 jours.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Exists, F, OuterRef
from django.template.loader import render_to_string
from django.utils import timezone

from capsules.models import Capsule, Contribution, Recipient

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Envoie l'e-mail d'ouverture aux participants des capsules débloquées."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Compte sans rien envoyer.")
        parser.add_argument("--window-days", type=int, default=7,
                            help="Nombre de jours pendant lesquels un échec est retenté.")

    def handle(self, *args, dry_run, window_days, **options):
        now = timezone.now()
        due = (now - timedelta(days=window_days), now)
        letters = Contribution.objects.filter(
            notified_at=None, capsule__unlock_at__range=due)
        # Le créateur qui n'a pas écrit de lettre est prévenu lui aussi.
        creators = Capsule.objects.filter(
            creator_notified_at=None, unlock_at__range=due,
        ).exclude(contributions__user=F("creator"))

        # Un destinataire n’est dérangé que si une lettre l’attend, et une seule fois
        # s’il en a aussi écrit une.
        written = Contribution.objects.filter(capsule=OuterRef("capsule"))
        gifts = Recipient.objects.filter(
            Exists(written), ~Exists(written.filter(user__email=OuterRef("email"))),
            notified_at=None, capsule__unlock_at__range=due)

        jobs = [(Contribution, "notified_at", pk) for pk in letters.values_list("pk", flat=True)]
        jobs += [(Capsule, "creator_notified_at", pk)
                 for pk in creators.values_list("pk", flat=True)]
        jobs += [(Recipient, "notified_at", pk) for pk in gifts.values_list("pk", flat=True)]
        if dry_run:
            self.stdout.write(f"{len(jobs)} e-mail(s) à envoyer.")
            return

        self.mailer = get_connection()
        sent = failed = 0
        try:
            for model, field, pk in jobs:
                try:
                    sent += self.notify(model, field, pk)
                except Exception:
                    failed += 1
                    logger.exception("Échec d'envoi pour %s %s", model.__name__, pk)
                    self.mailer.close()  # repartir d'une connexion saine
        finally:
            self.mailer.close()
        self.stdout.write(f"{sent} e-mail(s) envoyé(s), {failed} échec(s).")
        if failed:
            raise CommandError(f"{failed} envoi(s) en échec, retentés au prochain passage.")

    @transaction.atomic
    def notify(self, model, field, pk):
        row = (model.objects.select_for_update(skip_locked=True)
               .filter(pk=pk, **{field: None}).first())
        if row is None:  # déjà pris en charge par une autre exécution
            return 0
        if model is Contribution:
            capsule, name, email = row.capsule, row.display_name, row.user.email
        elif model is Recipient:
            capsule, name, email = row.capsule, row.name, row.email
        else:
            capsule, name, email = row, row.creator_name, row.creator.email

        context = {
            "name": name,
            "capsule": capsule,
            "count": capsule.contributions.count(),
            "url": f"{settings.SITE_URL}/?c={capsule.token}",
            "site_url": settings.SITE_URL,
        }
        if model is Recipient:
            kind, subject = "gift", f"{name}, {capsule.creator_name} vous offre une capsule temporelle"
        else:
            kind, subject = "unlock", f"{name}, « {capsule.title} » vient de s’ouvrir"
        message = EmailMultiAlternatives(
            subject=subject,
            body=render_to_string(f"emails/{kind}.txt", context),
            to=[email],
            connection=self.mailer,
        )
        message.attach_alternative(render_to_string(f"emails/{kind}.html", context), "text/html")
        message.send()
        setattr(row, field, timezone.now())
        row.save(update_fields=[field])
        return 1
