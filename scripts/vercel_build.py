"""Étape de build sur Vercel : met la base à jour avant la mise en ligne.

Seule la production migre : une version d’essai ne doit pas modifier la base réelle.
"""
import os
import subprocess
import sys

if os.environ.get("VERCEL_ENV") == "production":
    # Les migrations passent par la connexion directe, pas par le pool de Neon.
    direct = os.environ.get("DATABASE_URL_UNPOOLED")
    env = {**os.environ, **({"DATABASE_URL": direct} if direct else {})}
    for command in (["migrate", "--noinput"], ["createcachetable"]):
        subprocess.run([sys.executable, "manage.py", *command], env=env, check=True)
else:
    print("Version d’essai : base non modifiée.")
