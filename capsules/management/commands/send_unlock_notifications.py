"""Prévient tout le monde que la capsule vient de s'ouvrir.

À lancer par cron, au moins une fois par jour. Une capsule est « annoncée »
(notification_sent) quand chaque personne concernée a reçu son message. D'ici là,
chaque envoi réussi est noté personne par personne : si un seul échoue, lui seul
est retenté au passage suivant, et les autres ne reçoivent rien en double.

Deux exécutions peuvent se chevaucher : chaque ligne est verrouillée pendant l'envoi.
"""
import logging

from django.core.mail import get_connection
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from capsules.emails import deliver, is_configured, without_link
from capsules.models import Capsule, Contribution, Recipient

logger = logging.getLogger(__name__)


def pending(capsule):
    """Les personnes encore à prévenir, sous la forme (modèle, champ, clé)."""
    letters = capsule.contributions.all()
    jobs = [(Contribution, "notified_at", pk)
            for pk in letters.filter(notified_at=None).values_list("pk", flat=True)]
    # Le créateur qui n'a pas écrit de lettre est prévenu lui aussi.
    if not capsule.creator_notified_at and not letters.filter(user=capsule.creator_id).exists():
        jobs.append((Capsule, "creator_notified_at", capsule.pk))
    # Un destinataire n’est dérangé que si une lettre l’attend, et une seule fois
    # s’il en a aussi écrit une.
    if letters.exists():
        gifts = capsule.recipients.filter(notified_at=None).exclude(
            email__in=letters.values("user__email"))
        jobs += [(Recipient, "notified_at", pk) for pk in gifts.values_list("pk", flat=True)]
    return jobs


class Command(BaseCommand):
    help = "Envoie l'e-mail d'ouverture aux participants des capsules débloquées."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Compte sans rien envoyer.")
        parser.add_argument("--capsule", type=int, help="Se limite à cette capsule (identifiant).")

    def handle(self, *args, dry_run, capsule=None, **options):
        due = Capsule.objects.filter(
            unlock_at__lte=timezone.now(), notification_sent=False).order_by("unlock_at")
        if capsule is not None:
            due = due.filter(pk=capsule)
        work = [(item, pending(item)) for item in due]
        total = sum(len(jobs) for _, jobs in work)
        if dry_run:
            self.stdout.write(f"{total} e-mail(s) à envoyer.")
            return

        # Sans moteur d'envoi, les messages s'afficheraient dans le journal et les gens
        # seraient marqués « prévenus » sans avoir rien reçu : mieux vaut attendre.
        if total and not is_configured():
            raise CommandError(
                f"RESEND_API_KEY ou SMTP_HOST n’est pas réglé : {total} e-mail(s) en attente.")

        self.mailer = get_connection()
        sent = failed = 0
        try:
            for capsule, jobs in work:
                for job in jobs:
                    try:
                        sent += self.notify(*job)
                    except Exception:
                        failed += 1
                        logger.exception("Échec d'envoi pour %s %s", job[0].__name__, job[2])
                        self.mailer.close()  # repartir d'une connexion saine
                # Relu en base : une autre exécution a pu échouer sur l'une des lignes.
                capsule.refresh_from_db()
                if not pending(capsule):
                    Capsule.objects.filter(pk=capsule.pk).update(notification_sent=True)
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

        kind, subject = (
            ("gift", "{name}, {creator} vous offre une capsule temporelle") if model is Recipient
            else ("unlock", "{name}, « {title} » vient de s’ouvrir"))
        deliver(kind, subject, email, capsule, {
            "name": without_link(name, "Bonjour"),
            "count": capsule.contributions.count(),
        }, self.mailer)
        setattr(row, field, timezone.now())
        row.save(update_fields=[field])
        return 1
