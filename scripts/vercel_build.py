"""Étape de build sur Vercel : met la base à jour avant la mise en ligne.

Seule la production migre : une version d’essai ne doit pas modifier la base réelle.
"""
import os
import subprocess
import sys

REQUIRED = {
    "SECRET_KEY": "une longue suite aléatoire",
    "DATABASE_URL": "ajoutée par la base Neon, onglet Storage du projet",
    "CRON_SECRET": "16 caractères ou plus, pour l’envoi des e-mails",
}

if os.environ.get("VERCEL_ENV") == "production":
    missing = [name for name in REQUIRED if not os.environ.get(name)]
    if missing:
        lines = "\n".join(f"  - {name} : {REQUIRED[name]}" for name in missing)
        sys.exit("\nVariables à ajouter dans Vercel (Settings > Environment Variables), "
                 f"puis relancer le déploiement :\n{lines}\n")
    if not any(os.environ.get(name) for name in ("RESEND_API_KEY", "SMTP_HOST", "EMAIL_HOST")):
        print("\nATTENTION : ni RESEND_API_KEY ni SMTP_HOST. Le site fonctionne, "
              "mais aucun e-mail ne partira.\n")
    # Les migrations passent par la connexion directe, pas par le pool de Neon.
    direct = os.environ.get("DATABASE_URL_UNPOOLED")
    env = {**os.environ, **({"DATABASE_URL": direct} if direct else {})}
    for command in (["migrate", "--noinput"], ["createcachetable"]):
        subprocess.run([sys.executable, "manage.py", *command], env=env, check=True)
else:
    print("Version d’essai : base non modifiée.")
