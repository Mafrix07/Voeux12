# Vœux12

Une capsule temporelle de groupe. Chacun écrit une lettre, elles sont scellées ensemble, et tout le monde les ouvre le même jour, un an plus tard.

Une capsule peut aussi **s'offrir** : on indique jusqu'à 5 destinataires, qui la reçoivent par e-mail le jour choisi sans avoir rien reçu avant.

Django REST Framework, PostgreSQL et un frontend en JavaScript natif : ni framework, ni étape de build.

## Essayer en local

Il faut Python 3.12 ou plus et une base PostgreSQL.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # DEBUG=true, DATABASE_URL, MEDIA_ROOT=./private_media
python manage.py migrate
python manage.py createcachetable    # compteurs anti-spam
python manage.py runserver
```

Ouvrez http://localhost:8000. En local, laissez `EMAIL_HOST` vide : les e-mails s'affichent dans la console.

Tests : `python manage.py test` (l'utilisateur PostgreSQL doit pouvoir créer une base).

Pour voir une révélation sans attendre un an, avancez la date en base :

```sql
UPDATE capsules_capsule SET unlock_at = now() WHERE token = '…';
```

## Mettre en ligne

### Avec Vercel

Le projet est prêt : `vercel.json` règle la région (Francfort), les migrations et le cron.

1. `npx vercel login`, puis `npx vercel link` dans ce dossier.
2. Dans le projet Vercel, onglet **Storage**, créez une base **Neon** (PostgreSQL) à Francfort. `DATABASE_URL` est ajoutée toute seule.
3. Dans **Settings > Environment Variables**, pour *Production*, ajoutez `SECRET_KEY`, `CRON_SECRET` (16 caractères ou plus, lettres et chiffres), les `EMAIL_*` et `DEFAULT_FROM_EMAIL`.
4. `npx vercel --prod`.

`SITE_URL` prend l'adresse de production du projet. Fixez-la dès que vous avez votre domaine définitif, et ajoutez ce domaine à `ALLOWED_HOSTS`.

À savoir :

- **Les photos et les voix vont dans PostgreSQL**, car Vercel n'a pas de disque permanent. Comptez 0,5 à 2 Mo par lettre complète et surveillez la taille de la base.
- **Le cron passe une fois par jour**, entre 9 h et 10 h UTC : c'est la limite de la formule gratuite. Une capsule qui s'ouvre après ce passage est annoncée par e-mail le lendemain, mais reste lisible à l'heure prévue. Avec la formule Pro, mettez `*/10 * * * *` dans `vercel.json`.
- Seul un déploiement de production modifie la base. Ne branchez pas les versions d'essai sur la base réelle.

### Avec Docker

1. Copiez `.env.example` en `.env`, remplissez-le et ajoutez `POSTGRES_PASSWORD=…` (lettres et chiffres).
2. `docker compose up -d --build`. Les migrations sont appliquées au démarrage et les e-mails partent toutes les 10 minutes.
3. Placez un proxy HTTPS devant `127.0.0.1:8000`. Il doit transmettre `Host`, `X-Forwarded-For` et `X-Forwarded-Proto`.

### Sans Docker

```bash
pip install -r requirements.txt
python manage.py migrate && python manage.py createcachetable
python manage.py collectstatic --noinput
python -m whitenoise.compress frontend/public
gunicorn config.wsgi --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 120
```

Avec Nginx, prévoyez `client_max_body_size 6m;`.

### Cron, indispensable

Sans lui, aucun e-mail ne part le jour J :

```cron
*/10 * * * * cd /srv/voeux12 && .venv/bin/python manage.py send_unlock_notifications
```

La commande peut être relancée sans risque : chaque personne n'est marquée « prévenue » qu'après un envoi réussi, et un échec est retenté pendant 7 jours. `--dry-run` compte les messages en attente. Elle se termine en erreur si un envoi échoue, pour déclencher vos alertes.

### Avant d'ouvrir au public

- [ ] HTTPS actif : l'installation, le micro et le partage en dépendent.
- [ ] `SITE_URL` juste : les liens envoyés dans un an en dépendent. Si le domaine change, redirigez l'ancien.
- [ ] `MEDIA_ROOT` sur un disque **persistant**. Sur Render ou Railway, il faut un volume, sinon photos et voix disparaissent à chaque déploiement.
- [ ] Sauvegarde automatique de la base **et** de `MEDIA_ROOT`. C'est la promesse du produit : ces lettres doivent exister dans un an.
- [ ] SPF, DKIM et DMARC en place sur le domaine d'envoi.
- [ ] `NUM_PROXIES` conforme à votre hébergement.
- [ ] Mentions légales et politique de confidentialité à rédiger : l'app conserve des prénoms, des e-mails et des textes intimes.
- [ ] `python manage.py createsuperuser` pour accéder à `/admin/`.

## Variables d'environnement

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Clé secrète de Django, obligatoire hors `DEBUG` |
| `DEBUG` | `true` en développement seulement |
| `SITE_URL`, `ALLOWED_HOSTS` | Adresse publique et domaines acceptés |
| `DATABASE_URL` | `postgres://utilisateur:motdepasse@hôte:5432/base` |
| `MEDIA_ROOT` | Dossier privé et persistant des médias |
| `MEDIA_STORAGE` | `disk` (par défaut) ou `database` (par défaut sur Vercel) |
| `CRON_SECRET` | Ouvre `/api/cron/notifications/`, à appeler avec `Authorization: Bearer <secret>` |
| `NUM_PROXIES` | Nombre de proxys devant l'app, pour l'anti-spam |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | Serveur SMTP et expéditeur |
| `TIME_ZONE` | Fuseau des dates dans les e-mails |
| `THROTTLE_*` | Limites par adresse IP |

## API

| Méthode et route | Effet | Avant l'ouverture |
|---|---|---|
| `POST /api/capsules/` | Crée une capsule. `recipients: [{name, email}]` pour l'offrir | |
| `GET /api/capsules/<jeton>/` | Titre, mot du créateur, date, prénoms | Aucun texte, aucun e-mail |
| `POST /api/capsules/<jeton>/contributions/` | Scelle une lettre (multipart) | `403` une fois ouverte |
| `GET /api/capsules/<jeton>/reveal/` | Toutes les lettres | `403` |
| `GET /api/capsules/<jeton>/media/<id>/` | Photo ou voix | `403` |
| `GET /api/health/` | Surveillance | |
| `GET /api/cron/notifications/` | Envoie les e-mails du jour J, avec `CRON_SECRET` | |

## Ce que garantit le scellement, et ses limites

- L'ouverture dépend d'une seule règle, `Capsule.is_unlocked`, évaluée à l'heure du serveur. Ni l'API ni l'admin n'affichent une réponse avant la date. L'admin ne les affiche jamais.
- Les médias n'ont pas d'adresse publique. Les photos sont réencodées, donc sans position GPS.
- **Le lien fait office de clé.** Toute personne qui le possède peut écrire, puis lire à l'ouverture. Les e-mails ne sont pas vérifiés.
- **Les textes ne sont pas chiffrés en base.** Quelqu'un qui administre le serveur pourrait techniquement les lire. Évitez de promettre le contraire dans votre communication.
- **Les capsules offertes écrivent à des tiers.** Contre l'abus : 5 destinataires au plus, 10 capsules offertes par heure et par adresse IP (`THROTTLE_GIFT`), aucun lien accepté dans les noms, et rien n'est envoyé si aucune lettre n'a été écrite. L'e-mail du créateur n'étant pas vérifié, ajoutez cette vérification si le trafic grandit.
- Une lettre scellée ne se modifie pas. Pour l'effacer sur demande, supprimez la contribution dans `/admin/` : ses fichiers partent avec elle.

## Organisation

```
config/                     réglages et routes
capsules/                   modèles, API, tests
  management/commands/      send_unlock_notifications
  templates/emails/         e-mail du jour J
frontend/index.html         accueil et gabarits des écrans
frontend/sw.js              service worker (n'intercepte jamais /api/)
frontend/public/            css, js, polices, icônes, manifest.json
schema.sql                  schéma SQL, pour consultation
```

Couleurs, polices et espacements sont des variables en tête de `frontend/public/css/app.css`. Le numéro de version du cache PWA se calcule seul à chaque déploiement.

Polices Lora et Inter, sous licence SIL Open Font 1.1, hébergées avec le site.
