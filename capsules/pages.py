"""Les deux fichiers du frontend qui ont besoin du serveur : la page (aperçu de
partage au nom de la capsule) et le service worker (numéro de version)."""
import hashlib
import os
from functools import lru_cache

from django.conf import settings
from django.http import HttpResponse
from django.utils.html import escape
from django.views.decorators.http import require_safe

from .models import Capsule

DEFAULT_TITLE = "Vœux12, la capsule temporelle de ceux qui comptent"
DEFAULT_DESCRIPTION = (
    "Chacun écrit une lettre, elles sont scellées ensemble, "
    "et vous les ouvrez tous le même jour, un an plus tard."
)


def compute_build():
    """Empreinte du frontend : tout changement renouvelle le cache de la PWA."""
    # Sur Vercel, css et js vivent sur le CDN et non à côté du serveur : c’est le
    # numéro du déploiement qui signale leurs changements.
    digest = hashlib.sha256(os.environ.get("VERCEL_DEPLOYMENT_ID", "").encode())
    for path in sorted(settings.FRONTEND_DIR.rglob("*")):
        if path.is_file() and path.suffix not in (".gz", ".br"):
            digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()[:12]


cached_build = lru_cache(compute_build)


def read(name):
    return (settings.FRONTEND_DIR / name).read_text(encoding="utf-8")


@require_safe
def index(request):
    title, description, query = DEFAULT_TITLE, DEFAULT_DESCRIPTION, ""
    token = request.GET.get("c", "")
    if token:
        capsule = Capsule.objects.filter(token=token[:43]).first()
        if capsule:
            title = f"« {capsule.title} », une capsule Vœux12"
            description = (
                "La capsule est ouverte. Vos lettres vous attendent."
                if capsule.is_unlocked
                else f"{capsule.creator_name} vous invite à y sceller une lettre."
            )
            query = f"?c={capsule.token}"
    html = read("index.html")
    for key, value in {
        "%TITLE%": title, "%DESCRIPTION%": description,
        "%SITE_URL%": settings.SITE_URL, "%QUERY%": query,
    }.items():
        html = html.replace(key, escape(value))
    return HttpResponse(html, headers={"Cache-Control": "no-cache"})


@require_safe
def service_worker(request):
    build = compute_build() if settings.DEBUG else cached_build()
    return HttpResponse(
        read("sw.js").replace("__BUILD__", build),
        content_type="text/javascript; charset=utf-8",
        headers={"Cache-Control": "no-cache"},
    )
