from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Media


@receiver(post_delete, sender=Media)
def delete_media_file(sender, instance, **kwargs):
    """Supprimer un souvenir supprime aussi son fichier (droit à l’effacement)."""
    storage, name = instance.file.storage, instance.file.name
    if name:
        transaction.on_commit(lambda: storage.delete(name))
