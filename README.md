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

Ouvrez http://localhost:8000. En local, laissez `RESEND_API_KEY` et `SMTP_HOST` vides : les e-mails s'affichent dans la console.

Tests : `python manage.py test` (l'utilisateur PostgreSQL doit pouvoir créer une base).

Pour voir une révélation sans attendre un an, créez une capsule qui s'ouvre aujourd'hui, quelques minutes plus tard, écrivez une lettre, puis laissez la page de la capsule ouverte.

## Mettre en ligne

### Avec Vercel

Le projet est prêt : `vercel.json` règle la région (Francfort), les migrations et le cron.

1. `npx vercel login`, puis `npx vercel link` dans ce dossier.
2. Dans le projet Vercel, onglet **Storage**, créez une base **Neon** (PostgreSQL) à Francfort. `DATABASE_URL` est ajoutée toute seule.
3. Dans **Settings > Environment Variables**, pour *Production*, ajoutez `SECRET_KEY`, `CRON_SECRET` (16 caractères ou plus, lettres et chiffres), puis de quoi envoyer les e-mails (voir [E-mails](#e-mails)).
4. `npx vercel --prod`.

`APP_BASE_URL` prend l'adresse de production du projet. Fixez-la dès que vous avez votre domaine définitif, et ajoutez ce domaine à `ALLOWED_HOSTS`.

À savoir :

- **Les photos et les voix vont dans PostgreSQL**, car Vercel n'a pas de disque permanent. Comptez 0,5 à 2 Mo par lettre complète et surveillez la taille de la base.
- **Le cron passe une fois par jour**, entre 9 h et 10 h UTC : c'est la limite de la formule gratuite. Pour que les e-mails partent à la minute choisie, voir [L'heure exacte](#lheure-exacte).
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
python -m whitenoise.compress staticfiles
gunicorn config.wsgi --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 120
```

Avec Nginx, prévoyez `client_max_body_size 6m;`.

### E-mails

| Quand | À qui | Contenu |
|---|---|---|
| Une lettre est scellée | La personne qui l'a écrite, jamais le destinataire d'une capsule offerte | « Votre mot est en sécurité », la date et le lien privé |
| Le jour J | Chaque participant, le créateur, et les destinataires si au moins une lettre existe | Le lien vers la capsule ouverte |

Choisissez **un** moyen d'envoi. Il est reconnu aux clés présentes :

```bash
# Resend : vérifiez d'abord votre domaine sur resend.com/domains
RESEND_API_KEY=re_…
DEFAULT_FROM_EMAIL=Vœux12 <bonjour@votre-domaine.fr>

# ou SMTP, par exemple Gmail avec un mot de passe d'application
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=voeux12.app@gmail.com
SMTP_PASSWORD=…
```

Sans domaine vérifié, Resend n'accepte d'écrire qu'à l'adresse de votre propre compte.

Si l'envoi d'une confirmation échoue, la lettre reste scellée et l'erreur est notée dans le journal ; la confirmation n'est pas retentée. En production sans moyen d'envoi, rien n'est perdu : les messages du jour J attendent que vous l'ayez réglé.

### Cron quotidien, indispensable

Sans lui, aucun e-mail ne part le jour J. Une fois par jour suffit, par exemple à 9 h, l'heure d'ouverture par défaut :

```cron
CRON_TZ=Europe/Paris
5 9 * * * cd /srv/voeux12 && .venv/bin/python manage.py send_unlock_notifications >> /var/log/voeux12-cron.log 2>&1
```

Sur votre propre serveur, pour prévenir dans les dix minutes, remplacez `5 9 * * *` par `*/10 * * * *`.

- **Sur Vercel**, rien à installer : `vercel.json` appelle `/api/cron/notifications/` chaque jour, protégé par `CRON_SECRET`.
- **Avec Docker**, le service `notifications` s'en charge toutes les 10 minutes.
- **Ailleurs, sans cron** : faites appeler `https://votre-domaine/api/cron/notifications/` chaque jour par un service externe, avec l'en-tête `Authorization: Bearer <CRON_SECRET>`.

#### L'heure exacte

L'ouverture se choisit à la minute, même pour aujourd'hui (deux minutes d'avance au moins). La capsule s'ouvre toujours à l'heure. Trois choses font partir les e-mails, sans jamais de doublon :

1. **QStash, à la minute exacte.** Créez un compte gratuit sur [upstash.com](https://upstash.com), ouvrez QStash, et copiez `QSTASH_TOKEN` et `QSTASH_URL` dans les variables d'environnement. `CRON_SECRET` et `APP_BASE_URL` doivent être justes. L'app programme un seul appel par heure d'ouverture : QStash reçoit cette heure et `CRON_SECRET`, jamais le lien ni une adresse.
2. **La première personne présente.** Si quelqu'un regarde la capsule au moment où elle s'ouvre, ou la visite ensuite, sa page fait partir les e-mails.
3. **Le cron**, en filet de sécurité.

Sans QStash et sans visiteur, l'e-mail attend le passage suivant du cron. Évitez d'interroger `/api/cron/notifications/` chaque minute avec Neon gratuit : la base ne s'endormirait plus et le quota du mois serait épuisé en deux à trois semaines.

La commande traite les capsules ouvertes dont `notification_sent` est faux. Elle peut être relancée sans risque : chaque personne n'est marquée « prévenue » qu'après un envoi réussi, et la capsule ne passe à `notification_sent = true` qu'une fois tout le monde prévenu. Un échec est retenté à chaque passage, sans renvoyer aux autres. `--dry-run` compte les messages en attente. Elle se termine en erreur si un envoi échoue, pour déclencher vos alertes.

### Avant d'ouvrir au public

- [ ] HTTPS actif : l'installation, le micro et le partage en dépendent.
- [ ] `APP_BASE_URL` juste : les liens envoyés dans un an en dépendent. Si le domaine change, redirigez l'ancien.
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
| `APP_BASE_URL`, `ALLOWED_HOSTS` | Adresse publique, sans `/` final, et domaines acceptés. `SITE_URL` reste accepté |
| `DATABASE_URL` | `postgres://utilisateur:motdepasse@hôte:5432/base` |
| `MEDIA_ROOT` | Dossier privé et persistant des médias |
| `MEDIA_STORAGE` | `disk` (par défaut) ou `database` (par défaut sur Vercel) |
| `CRON_SECRET` | Ouvre `/api/cron/notifications/`, à appeler avec `Authorization: Bearer <secret>` |
| `QSTASH_TOKEN`, `QSTASH_URL` | Facultatif : e-mails à la minute exacte de l'ouverture |
| `NUM_PROXIES` | Nombre de proxys devant l'app, pour l'anti-spam |
| `EMAIL_BACKEND` | Facultatif : `resend`, `smtp` ou `console`. Déduit des clés présentes |
| `RESEND_API_KEY` | Clé d'API Resend |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | Serveur SMTP. Les anciens noms `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER` et `EMAIL_HOST_PASSWORD` restent acceptés |
| `DEFAULT_FROM_EMAIL` | Expéditeur, par exemple `Vœux12 <bonjour@votre-domaine.fr>` |
| `TIME_ZONE` | Fuseau des dates dans les e-mails, quand celui du créateur est inconnu |
| `THROTTLE_*` | Limites par adresse IP |

## API

| Méthode et route | Effet | Avant l'ouverture |
|---|---|---|
| `POST /api/capsules/` | Crée une capsule. `recipients: [{name, email}]` pour l'offrir | |
| `GET /api/capsules/<jeton>/` | Titre, mot du créateur, date, prénoms | Aucun texte, aucun e-mail |
| `POST /api/capsules/<jeton>/contributions/` | Scelle une lettre (multipart) | `403` une fois ouverte |
| `GET /api/capsules/<jeton>/reveal/` | Toutes les lettres | `403` |
| `POST /api/capsules/<jeton>/announce/` | Fait partir les e-mails d'ouverture, une seule fois | `403` |
| `GET /api/capsules/<jeton>/media/<id>/` | Photo ou voix | `403` |
| `GET /api/health/` | Surveillance | |
| `GET /api/cron/notifications/` | Envoie les e-mails du jour J, avec `CRON_SECRET` | |
| `GET /api/cron/wake/` | Idem, appelée par QStash à l'heure exacte | |

## Ce que garantit le scellement, et ses limites

- L'ouverture dépend d'une seule règle, `Capsule.is_unlocked`, évaluée à l'heure du serveur. Ni l'API ni l'admin n'affichent une réponse avant la date. L'admin ne les affiche jamais.
- Les médias n'ont pas d'adresse publique. Les photos sont réencodées, donc sans position GPS.
- **Le lien fait office de clé.** Toute personne qui le possède peut écrire, puis lire à l'ouverture. Les e-mails ne sont pas vérifiés.
- **Les textes ne sont pas chiffrés en base.** Quelqu'un qui administre le serveur pourrait techniquement les lire. Évitez de promettre le contraire dans votre communication.
- **Les capsules offertes écrivent à des tiers.** Contre l'abus : 5 destinataires au plus, 10 capsules offertes par heure et par adresse IP (`THROTTLE_GIFT`), aucun lien accepté dans les noms, et rien n'est envoyé si aucune lettre n'a été écrite. L'e-mail du créateur n'étant pas vérifié, ajoutez cette vérification si le trafic grandit.
- **La confirmation part vers une adresse non vérifiée**, avec le lien privé. Contre l'abus : 10 confirmations par heure et par adresse au plus, et un titre ou un prénom qui contient un lien est remplacé par une formule neutre. Une adresse mal tapée enverrait tout de même le lien à quelqu'un d'autre.
- Une lettre scellée ne se modifie pas. Pour l'effacer sur demande, supprimez la contribution dans `/admin/` : ses fichiers partent avec elle.

## Organisation

```
config/                     réglages et routes
capsules/                   modèles, API, tests
  management/commands/      send_unlock_notifications
  templates/emails/         confirmation, ouverture, capsule offerte
  emails.py, resend.py      composition des e-mails, envoi par Resend
  schedule.py               réveil à la minute exacte (QStash)
frontend/index.html         accueil et gabarits des écrans
frontend/sw.js              service worker (n'intercepte jamais /api/)
frontend/public/            css, js, polices, icônes, manifest.json
schema.sql                  schéma SQL, pour consultation
```

Couleurs, polices et espacements sont des variables en tête de `frontend/public/css/app.css`. Le numéro de version du cache PWA se calcule seul à chaque déploiement.

Polices Lora et Inter, sous licence SIL Open Font 1.1, hébergées avec le site.
