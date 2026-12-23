"""Contrôle des fichiers reçus. On ne croit ni le nom, ni le type annoncé."""
import io
import warnings

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps
from rest_framework import serializers

MAX_PIXELS = 40_000_000
MAX_SIDE = 1600


def clean_photo(upload):
    """Décode puis réencode la photo : élimine les fichiers piégés et les
    métadonnées EXIF, dont la position GPS."""
    if upload.size > settings.MAX_PHOTO_BYTES:
        raise serializers.ValidationError("Cette photo est trop lourde (2 Mo maximum).")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(upload, formats=["JPEG", "PNG", "WEBP"])
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("trop de pixels")
            image = ImageOps.exif_transpose(image).convert("RGB")
    except Exception as exc:
        raise serializers.ValidationError(
            "Cette image n’a pas pu être lue. Essayez une photo JPEG ou PNG."
        ) from exc
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    image.info.clear()
    out = io.BytesIO()
    image.save(out, "JPEG", quality=82, optimize=True)
    return ContentFile(out.getvalue(), name="photo.jpg"), "image/jpeg"


def clean_audio(upload):
    if upload.size > settings.MAX_AUDIO_BYTES:
        raise serializers.ValidationError("Cette note vocale est trop lourde (2 Mo maximum).")
    head = upload.read(12)
    upload.seek(0)
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return upload, "audio/webm"
    if head.startswith(b"OggS"):
        return upload, "audio/ogg"
    if head[4:8] == b"ftyp":
        return upload, "audio/mp4"
    raise serializers.ValidationError("Ce format audio n’est pas pris en charge.")
