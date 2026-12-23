"""Photos et voix rangées dans PostgreSQL, pour les hébergements sans disque
permanent comme Vercel. S’active avec MEDIA_STORAGE=database."""
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.db.models.functions import Length


class DatabaseStorage(Storage):
    @property
    def files(self):
        from .models import StoredFile  # le modèle n’est pas prêt au chargement des réglages
        return StoredFile.objects

    def _open(self, name, mode="rb"):
        content = self.files.filter(name=name).values_list("content", flat=True).first()
        if content is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(content), name=name)

    def _save(self, name, content):
        content.seek(0)
        self.files.create(name=name, content=content.read())
        return name

    def exists(self, name):
        return self.files.filter(name=name).exists()

    def delete(self, name):
        self.files.filter(name=name).delete()

    def size(self, name):
        size = self.files.filter(name=name).values_list(Length("content"), flat=True).first()
        if size is None:
            raise FileNotFoundError(name)
        return size
