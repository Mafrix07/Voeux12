"""Envoi par l'API HTTP de Resend, sans dépendance supplémentaire.

Même contrat que les autres moteurs d'e-mail de Django : le reste du code ne
sait pas s'il parle à Resend, à un serveur SMTP ou à la console.
"""
import hashlib
import json
import time
import urllib.error
import urllib.request

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

API_URL = "https://api.resend.com/emails"
ATTEMPTS = 3


class ResendError(OSError):
    pass


class ResendBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            try:
                self.post(self.payload(message))
                sent += 1
            except Exception:
                if not self.fail_silently:
                    raise
        return sent

    @staticmethod
    def payload(message):
        data = {
            "from": message.from_email,
            "to": message.to,
            "subject": message.subject,
            "text": message.body,
        }
        if message.reply_to:
            data["reply_to"] = message.reply_to
        for content, mimetype in getattr(message, "alternatives", []):
            if mimetype == "text/html":
                data["html"] = content
        return json.dumps(data, ensure_ascii=False, sort_keys=True).encode()

    def post(self, body):
        request = urllib.request.Request(API_URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "voeux12/1.0",  # exigé par Resend
            # Le même message renvoyé dans les 24 h n'arrive qu'une fois, même si
            # notre connexion a été coupée juste après le premier envoi.
            "Idempotency-Key": hashlib.sha256(body).hexdigest(),
        })
        for attempt in range(1, ATTEMPTS + 1):
            try:
                with urllib.request.urlopen(request, timeout=settings.EMAIL_TIMEOUT):
                    return
            except urllib.error.HTTPError as exc:
                detail = exc.read(1000).decode(errors="replace")
                # Trop d'envois à la seconde : on patiente. Un quota épuisé, lui, attendra
                # le prochain passage du cron.
                if exc.code == 429 and "rate_limit_exceeded" in detail and attempt < ATTEMPTS:
                    wait = exc.headers.get("retry-after", "")
                    time.sleep(min(int(wait) if wait.isdigit() else 1, 5))
                    continue
                raise ResendError(f"Resend a répondu {exc.code} : {detail}") from exc
