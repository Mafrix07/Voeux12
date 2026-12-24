import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
from datetime import UTC, datetime, timedelta
from email.message import Message
from unittest import mock

from django.contrib.staticfiles import finders
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from .models import Capsule, Contribution, Media, Recipient, StoredFile, User

WEBM = b"\x1a\x45\xdf\xa3" + bytes(range(256)) * 4
SECRET = "J'ai peur de tout recommencer"


def photo(size=(2400, 1200), fmt="JPEG"):
    exif = Image.Exif()
    exif[0x010E] = "position-secrete"
    out = io.BytesIO()
    Image.new("RGB", size, "#C79C59").save(out, fmt, exif=exif)
    return SimpleUploadedFile("maison.jpg", out.getvalue(), "image/jpeg")


class Base(TestCase):
    def setUp(self):
        cache.clear()
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        settings = override_settings(
            MEDIA_ROOT=media, SECURE_SSL_REDIRECT=False, SITE_URL="https://voeux12.test",
            QSTASH_TOKEN="")
        settings.enable()
        self.addCleanup(settings.disable)

    def create(self, **extra):
        data = {"title": "Les 5", "creator_name": "Léa", "creator_email": "Lea@Example.com"}
        return self.client.post("/api/capsules/", data | extra, content_type="application/json")

    def capsule(self):
        return Capsule.objects.get(token=self.create().json()["token"])

    def write(self, capsule, email="tom@example.com", **extra):
        data = {"name": "Tom", "email": email, "q1": SECRET, "q3": "À nous"}
        response = self.client.post(f"/api/capsules/{capsule.token}/contributions/", data | extra)
        # À part : la confirmation immédiate a ses propres tests (ConfirmationTests).
        self.confirmations = mail.outbox[:]
        mail.outbox.clear()
        return response

    def unlock(self, capsule, ago=timedelta(minutes=1)):
        Capsule.objects.filter(pk=capsule.pk).update(unlock_at=timezone.now() - ago)


class CreationTests(Base):
    def test_defaults_to_one_year(self):
        response = self.create()
        self.assertEqual(response.status_code, 201)
        capsule = Capsule.objects.get()
        self.assertGreaterEqual(len(capsule.token), 32)
        self.assertAlmostEqual((capsule.unlock_at - timezone.now()).days, 365, delta=1)
        self.assertEqual(capsule.creator.email, "lea@example.com")
        self.assertNotIn("example.com", response.text)

    def test_rejects_bad_input(self):
        past = (timezone.now() - timedelta(days=1)).isoformat()
        far = (timezone.now() + timedelta(days=5000)).isoformat()
        for bad in ({"title": " "}, {"creator_email": "non"}, {"unlock_at": past},
                    {"unlock_at": far}, {"unlock_at": timezone.now().isoformat()}, {"website": "spam"}, {"title": "x" * 81}):
            self.assertEqual(self.create(**bad).status_code, 400, bad)
        self.assertEqual(Capsule.objects.count(), 0)

    def test_title_cannot_break_mail_headers(self):
        self.create(title="Nous\nBcc: x@y.z")
        self.assertEqual(Capsule.objects.get().title, "Nous Bcc: x@y.z")

    def test_throttled(self):
        codes = [self.create().status_code for _ in range(21)]
        self.assertEqual(codes[19:], [201, 429])


class SealTests(Base):
    def test_nothing_leaks_before_unlock(self):
        capsule = self.capsule()
        audio = SimpleUploadedFile("v.webm", WEBM)
        self.assertEqual(self.write(capsule, photo=photo(), audio=audio).status_code, 201)
        base = f"/api/capsules/{capsule.token}/"
        status = self.client.get(base)
        self.assertEqual([m["name"] for m in status.json()["members"]], ["Tom"])
        self.assertEqual(set(status.json()["members"][0]), {"name", "sealed_at"})
        for text in (SECRET, "example.com", "media", "photo"):
            self.assertNotIn(text, status.text)
        reveal = self.client.get(base + "reveal/")
        self.assertEqual(reveal.status_code, 403)
        self.assertEqual(set(reveal.json()), {"detail"})
        for media in Media.objects.all():
            self.assertEqual(self.client.get(f"{base}media/{media.id}/").status_code, 403)

    def test_admin_never_shows_letters(self):
        capsule = self.capsule()
        self.write(capsule)
        self.client.force_login(User.objects.create_superuser("a@example.com", "x" * 12))
        pk = Contribution.objects.get().pk
        page = self.client.get(f"/admin/capsules/contribution/{pk}/change/")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("tout recommencer", page.text)

    def test_opens_exactly_at_unlock_time(self):
        capsule = self.capsule()
        url = f"/api/capsules/{capsule.token}/reveal/"
        for delta, code in ((-1, 403), (0, 200)):
            now = capsule.unlock_at + timedelta(microseconds=delta)
            with mock.patch("capsules.models.timezone.now", return_value=now):
                self.assertEqual(self.client.get(url).status_code, code)

    def test_one_letter_per_person_and_none_after_unlock(self):
        capsule = self.capsule()
        self.assertEqual(self.write(capsule).status_code, 201)
        self.assertEqual(self.write(capsule, email="TOM@example.com").status_code, 409)
        self.unlock(capsule)
        self.assertEqual(self.write(capsule, email="new@example.com").status_code, 403)

    def test_rejects_bad_input(self):
        capsule = self.capsule()
        for bad in ({"q1": "", "q3": " "}, {"email": "x"}, {"q1": "x" * 10001}, {"website": "s"},
                    {"photo": SimpleUploadedFile("a.jpg", b"<script>")},
                    {"audio": SimpleUploadedFile("a.webm", b"<html>" * 9)},
                    {"audio": SimpleUploadedFile("a.webm", WEBM), "audio_duration": 61},
                    {"audio": SimpleUploadedFile("a.webm", WEBM * 2100)}):
            self.assertEqual(self.write(capsule, **bad).status_code, 400, str(bad)[:80])
        huge = SimpleUploadedFile("a.jpg", b"0" * 6 * 1024 * 1024)
        self.assertEqual(self.write(capsule, photo=huge).status_code, 413)
        self.assertEqual(Contribution.objects.count(), 0)

    def test_line_breaks_count_once(self):
        capsule = self.capsule()
        lines = "a\n" * 4999 + "ab"  # 10 000 caractères, 14 999 une fois envoyés
        sent = lines.replace("\n", "\r\n")
        self.assertEqual(self.write(capsule, q1=sent + "c").status_code, 400)
        self.assertEqual(self.write(capsule, q1=sent, q2=sent, q3=sent).status_code, 201)
        self.assertEqual(Contribution.objects.get().q1, lines)

    def test_unknown_token(self):
        for path in ("", "reveal/", "contributions/"):
            method = self.client.post if path == "contributions/" else self.client.get
            self.assertEqual(method(f"/api/capsules/nope/{path}").status_code, 404)


class RevealTests(Base):
    def setUp(self):
        super().setUp()
        self.cap = self.capsule()
        audio = SimpleUploadedFile("v.webm", WEBM)
        self.write(self.cap, photo=photo(), audio=audio, audio_duration=12)
        self.unlock(self.cap)
        self.data = self.client.get(f"/api/capsules/{self.cap.token}/reveal/").json()
        self.media = {m["kind"]: m for m in self.data["contributions"][0]["media"]}

    def test_reveal(self):
        self.assertEqual(self.data["contributions"][0]["q1"], SECRET)
        self.assertEqual(self.media["audio"]["duration"], 12)
        self.assertNotIn("example.com", str(self.data))

    def test_photo_is_resized_and_stripped(self):
        response = self.client.get(self.media["photo"]["url"])
        body = b"".join(response.streaming_content)
        image = Image.open(io.BytesIO(body))
        self.assertEqual(image.size, (1600, 800))
        self.assertFalse(image.getexif())
        self.assertNotIn(b"position-secrete", body)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_audio_range(self):
        url, size = self.media["audio"]["url"], len(WEBM)
        for header, expected in (("bytes=0-1", WEBM[:2]), ("bytes=1000-", WEBM[1000:]),
                                 ("bytes=-5", WEBM[-5:])):
            response = self.client.get(url, headers={"Range": header})
            self.assertEqual((response.status_code, response.content), (206, expected))
        self.assertTrue(response["Content-Range"].endswith(f"/{size}"))
        self.assertEqual(self.client.get(url, headers={"Range": "bytes=9999-"}).status_code, 416)

    def test_media_is_bound_to_its_capsule(self):
        other = self.capsule()
        self.unlock(other)
        url = self.media["photo"]["url"].replace(self.cap.token, other.token)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_deleting_removes_files(self):
        file = Media.objects.first().file
        with self.captureOnCommitCallbacks(execute=True):
            Contribution.objects.all().delete()
        self.assertFalse(file.storage.exists(file.name))


class NotificationTests(Base):
    def run_command(self):
        call_command("send_unlock_notifications", stdout=io.StringIO())

    def test_sent_once_to_everyone(self):
        capsule = self.capsule()
        self.write(capsule)
        self.write(capsule, email="zoe@example.com")
        self.run_command()
        self.assertEqual(mail.outbox, [])
        self.unlock(capsule)
        self.run_command()
        self.run_command()
        self.assertEqual(sorted(m.to[0] for m in mail.outbox),
                         ["lea@example.com", "tom@example.com", "zoe@example.com"])
        self.assertIn(f"https://voeux12.test/?c={capsule.token}", mail.outbox[0].body)
        self.assertNotIn(SECRET, mail.outbox[0].body)

    def test_creator_who_wrote_gets_one_mail(self):
        capsule = self.capsule()
        self.write(capsule, email="lea@example.com")
        self.unlock(capsule)
        self.run_command()
        self.assertEqual(len(mail.outbox), 1)

    def test_failure_is_retried_without_duplicates(self):
        capsule = self.capsule()
        self.write(capsule)
        self.unlock(capsule)
        real = mail.EmailMultiAlternatives.send

        def flaky(message, *args, **kwargs):
            if message.to == ["tom@example.com"]:
                raise OSError("smtp")
            return real(message, *args, **kwargs)

        with mock.patch("django.core.mail.EmailMultiAlternatives.send", flaky), \
                self.assertLogs("capsules", "ERROR"), self.assertRaises(CommandError):
            self.run_command()
        self.run_command()
        self.assertEqual([m.to[0] for m in mail.outbox], ["lea@example.com", "tom@example.com"])

    def test_capsule_is_marked_only_once_everyone_was_told(self):
        capsule, later = self.capsule(), self.capsule()
        self.write(capsule)
        self.unlock(capsule, ago=timedelta(days=30))  # un cron en panne ne fait rien perdre
        sent = lambda c: Capsule.objects.get(pk=c.pk).notification_sent  # noqa: E731
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError), \
                self.assertLogs("capsules", "ERROR"), self.assertRaises(CommandError):
            self.run_command()
        self.assertFalse(sent(capsule))
        self.run_command()
        self.assertEqual(len(mail.outbox), 2)
        self.assertTrue(sent(capsule))
        self.assertFalse(sent(later))

    def test_dry_run_changes_nothing(self):
        capsule = self.capsule()
        self.unlock(capsule)
        out = io.StringIO()
        call_command("send_unlock_notifications", "--dry-run", stdout=out)
        self.assertIn("1 e-mail", out.getvalue())
        self.assertEqual(mail.outbox, [])
        self.assertFalse(Capsule.objects.get().notification_sent)


class ConfirmationTests(Base):
    def test_member_is_reassured_at_once(self):
        capsule = self.capsule()
        self.assertEqual(self.write(capsule).status_code, 201)
        [message] = self.confirmations
        self.assertEqual(message.to, ["tom@example.com"])
        year = str(timezone.localtime(capsule.unlock_at).year)
        for body in (message.body, message.alternatives[0].content):
            self.assertIn("en sécurité", body)
            self.assertIn(year, body)
            self.assertIn(f"https://voeux12.test/?c={capsule.token}", body)
            self.assertIn("même pour Léa", body)
            self.assertNotIn(SECRET, body)
        for color in ("#F9F8F6", "#1F2421", "#1A2B3C", "#C89F5D"):
            self.assertIn(color, message.alternatives[0].content)

    def test_recipient_of_a_gift_is_never_told(self):
        gift = {"recipients": [{"name": "Maman", "email": "Maman@Example.com"},
                               {"name": "Papa", "email": "papa@example.com"}]}
        capsule = Capsule.objects.get(token=self.create(**gift).json()["token"])
        self.assertEqual(mail.outbox, [])
        self.write(capsule)
        self.assertEqual([m.to for m in self.confirmations], [["tom@example.com"]])
        self.assertIn("Votre lettre pour Maman et Papa", self.confirmations[0].body)
        # Même si quelqu'un signe une lettre avec son adresse.
        self.assertEqual(self.write(capsule, email="MAMAN@example.com").status_code, 201)
        self.assertEqual(self.confirmations, [])

    def test_refused_letters_send_nothing(self):
        capsule = self.capsule()
        self.write(capsule)
        for bad, code in (({}, 409), ({"email": "x"}, 400), ({"website": "s"}, 400)):
            self.assertEqual(self.write(capsule, **bad).status_code, code)
            self.assertEqual(self.confirmations, [])

    def test_mail_failure_never_breaks_sealing(self):
        capsule = self.capsule()
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError), \
                self.assertLogs("capsules", "ERROR"):
            response = self.write(capsule)
        self.assertEqual((response.status_code, set(response.json())), (201, {"name", "sealed_at"}))
        self.assertEqual(Contribution.objects.count(), 1)

    def test_not_configured_in_production(self):
        """Le lien privé ne doit pas finir dans le journal du serveur."""
        console = "django.core.mail.backends.console.EmailBackend"
        with override_settings(EMAIL_BACKEND=console), self.assertLogs("capsules", "WARNING"), \
                mock.patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(self.write(self.capsule()).status_code, 201)
        self.assertEqual(out.getvalue(), "")

    def test_cannot_be_used_to_spam(self):
        token = self.create(title="Gagnez sur spam.example").json()["token"]
        self.write(Capsule.objects.get(token=token), name="www.spam.example")
        [message] = self.confirmations
        self.assertNotIn("spam", message.subject + message.body + message.alternatives[0].content)
        with self.assertLogs("capsules", "WARNING"):
            counts = []
            for _ in range(11):
                self.write(self.capsule())
                counts.append(len(self.confirmations))
        self.assertEqual(counts, [1] * 9 + [0, 0])

    def test_html_is_escaped(self):
        self.write(self.capsule(), name="<b>Tom</b>")
        self.assertIn("&lt;b&gt;Tom", self.confirmations[0].alternatives[0].content)
        self.assertIn("<b>Tom</b>", self.confirmations[0].body)


@override_settings(EMAIL_BACKEND="capsules.resend.ResendBackend", RESEND_API_KEY="re_test",
                   DEFAULT_FROM_EMAIL="Vœux12 <bonjour@voeux12.test>")
class ResendTests(Base):
    def error(self, code, name, **headers):
        info = Message()
        for key, value in headers.items():
            info[key.replace("_", "-")] = value
        return urllib.error.HTTPError(
            "https://api.resend.com", code, "", info, io.BytesIO(json.dumps({"name": name}).encode()))

    def send(self, *effects):
        """Laisse Django envoyer un message, avec un Resend simulé."""
        ok = mock.MagicMock()
        message = mail.EmailMultiAlternatives("Été", "texte", to=["tom@example.com"])
        message.attach_alternative("<p>html</p>", "text/html")
        with mock.patch("urllib.request.urlopen", side_effect=[*effects, ok, ok]) as api, \
                mock.patch("time.sleep") as self.sleep:
            try:
                message.send()
            finally:
                self.calls = api.call_args_list
        return self.calls[0].args[0]

    def test_request(self):
        request = self.send()
        self.assertEqual(request.full_url, "https://api.resend.com/emails")
        self.assertEqual(request.get_header("Authorization"), "Bearer re_test")
        self.assertTrue(request.get_header("User-agent"))
        self.assertEqual(json.loads(request.data), {
            "from": "Vœux12 <bonjour@voeux12.test>", "to": ["tom@example.com"],
            "subject": "Été", "text": "texte", "html": "<p>html</p>"})
        self.assertEqual(request.get_header("Idempotency-key"),
                         self.send().get_header("Idempotency-key"))

    def test_waits_when_too_fast_but_not_when_out_of_quota(self):
        self.send(self.error(429, "rate_limit_exceeded", retry_after="2"))
        self.assertEqual(len(self.calls), 2)
        self.sleep.assert_called_once_with(2)
        with self.assertRaisesMessage(OSError, "daily_quota_exceeded"):
            self.send(self.error(429, "daily_quota_exceeded"))
        self.assertEqual(len(self.calls), 1)

    def test_refusal_keeps_people_pending(self):
        capsule = self.capsule()
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            self.write(capsule)
        self.unlock(capsule)
        refused = [self.error(403, "validation_error"), self.error(403, "validation_error")]
        with mock.patch("urllib.request.urlopen", side_effect=refused), \
                self.assertLogs("capsules", "ERROR") as logs, self.assertRaises(CommandError):
            call_command("send_unlock_notifications", stdout=io.StringIO())
        self.assertNotIn("re_test", str(logs.output))
        self.assertIsNone(Contribution.objects.get().notified_at)
        self.assertFalse(Capsule.objects.get().notification_sent)


class EmailSettingsTests(Base):
    KEYS = ("EMAIL_BACKEND", "RESEND_API_KEY", "SMTP_HOST", "SMTP_PORT", "SMTP_USER",
            "SMTP_PASSWORD", "EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD",
            "EMAIL_USE_SSL", "EMAIL_USE_TLS", "DEFAULT_FROM_EMAIL", "APP_BASE_URL", "SITE_URL")

    def load(self, **env):
        """Charge les réglages dans un processus neuf, comme au démarrage."""
        code = ("import config.settings as s; print(s.EMAIL_BACKEND.split('.')[-2], s.EMAIL_HOST, "
                "s.EMAIL_PORT, s.EMAIL_USE_SSL, s.EMAIL_USE_TLS, s.SITE_URL, ascii(s.DEFAULT_FROM_EMAIL), "
                "sep='|')")
        run = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, **dict.fromkeys(self.KEYS, ""), "DEBUG": "1",
                 "PYTHONUTF8": "1", **env})
        return run.stdout.strip() or run.stderr.strip().splitlines()[-1]

    def test_engine_follows_the_keys_present(self):
        sender = {"DEFAULT_FROM_EMAIL": "a@b.fr"}
        self.assertTrue(self.load().startswith("console||587|False|True|http://localhost:8000|"))
        self.assertTrue(self.load(RESEND_API_KEY="re_x", **sender).startswith("resend|"))
        smtp = self.load(SMTP_HOST="smtp.test", SMTP_PORT="465", SMTP_USER="moi@test.fr",
                         APP_BASE_URL="https://v.test/")
        self.assertEqual(smtp, "smtp|smtp.test|465|True|False|https://v.test|"
                               + ascii("Vœux12 <moi@test.fr>"))
        # Les anciens noms, déjà réglés en ligne, restent valables.
        self.assertTrue(self.load(EMAIL_HOST="old.test", SITE_URL="https://o.test", **sender)
                        .startswith("smtp|old.test|587|False|True|https://o.test|"))
        self.assertTrue(self.load(EMAIL_BACKEND="console", RESEND_API_KEY="re_x").startswith("console|"))

    def test_half_configured_is_refused_at_startup(self):
        for env, hint in (({"EMAIL_BACKEND": "resend"}, "RESEND_API_KEY"),
                          ({"EMAIL_BACKEND": "smtp"}, "SMTP_HOST"),
                          ({"EMAIL_BACKEND": "pigeon"}, "EMAIL_BACKEND"),
                          ({"RESEND_API_KEY": "re_x"}, "DEFAULT_FROM_EMAIL")):
            self.assertRegex(self.load(**env), f"ImproperlyConfigured.*{hint}")


class GiftTests(Base):
    MAMAN = {"name": "Maman", "email": "Maman@Example.com"}

    def gift(self, **extra):
        response = self.create(recipients=[self.MAMAN], **extra)
        self.assertEqual(response.status_code, 201, response.text)
        return Capsule.objects.get(token=response.json()["token"])

    def run_command(self):
        call_command("send_unlock_notifications", stdout=io.StringIO())

    def test_names_are_shown_but_never_emails(self):
        capsule = self.gift()
        status = self.client.get(f"/api/capsules/{capsule.token}/")
        self.assertEqual(status.json()["recipients"], ["Maman"])
        self.write(capsule)
        self.unlock(capsule)
        reveal = self.client.get(f"/api/capsules/{capsule.token}/reveal/")
        self.assertEqual(reveal.json()["recipients"], ["Maman"])
        self.assertNotIn("example.com", (status.text + reveal.text).lower())

    def test_recipient_hears_nothing_until_the_day_then_once(self):
        capsule = self.gift()
        self.write(capsule)
        self.run_command()
        self.assertEqual(mail.outbox, [])
        self.unlock(capsule)
        self.run_command()
        self.run_command()
        sent = [m for m in mail.outbox if m.to == ["maman@example.com"]]
        self.assertEqual(len(sent), 1)
        self.assertIn("Léa vous offre", sent[0].subject)
        self.assertIn(capsule.token, sent[0].body)
        self.assertNotIn(SECRET, sent[0].body)
        self.assertEqual(len(mail.outbox), 3)  # Tom, Léa et Maman

    def test_empty_gift_is_not_announced(self):
        self.unlock(self.gift())
        self.run_command()
        self.assertEqual([m.to for m in mail.outbox], [["lea@example.com"]])

    def test_recipient_who_wrote_gets_one_mail(self):
        capsule = self.gift()
        self.write(capsule, email="maman@example.com")
        self.unlock(capsule)
        self.run_command()
        self.assertEqual(sum(m.to == ["maman@example.com"] for m in mail.outbox), 1)

    def test_rejects_abuse(self):
        many = [{"name": "x", "email": f"{i}@example.com"} for i in range(6)]
        for bad in ({"recipients": many}, {"recipients": [self.MAMAN, self.MAMAN]},
                    {"recipients": [{"name": "x", "email": "non"}]}, {"recipients": "x"},
                    {"recipients": [self.MAMAN], "title": "Gagnez sur http://spam.test"}):
            cache.clear()
            self.assertEqual(self.create(**bad).status_code, 400, bad)
        self.assertFalse(Recipient.objects.exists() or Capsule.objects.exists())

    def test_gifts_are_throttled_apart(self):
        codes = [self.create(recipients=[self.MAMAN]).status_code for _ in range(11)]
        self.assertEqual(codes[9:], [201, 429])
        self.assertEqual(self.create().status_code, 201)


class SameDayTests(Base):
    """L'heure d'ouverture se choisit à la minute, même pour aujourd'hui."""

    def soon(self, **delta):
        return (timezone.now() + timedelta(**delta)).isoformat()

    def announce(self, capsule):
        return self.client.post(f"/api/capsules/{capsule.token}/announce/").status_code

    def test_can_open_in_a_few_minutes(self):
        moment = self.soon(minutes=5)
        self.assertEqual(self.create(unlock_at=moment).status_code, 201)
        self.assertEqual(Capsule.objects.get().unlock_at.isoformat(), moment)

    def test_confirmation_gives_the_exact_time(self):
        capsule = self.capsule()
        for moment, text, zone in ((datetime(2030, 12, 23, 13, 35, tzinfo=UTC), "à 14\u00a0h\u00a035 ", "(GMT+1)"),
                             (datetime(2030, 7, 1, 7, 0, tzinfo=UTC), "à 9\u00a0h ", "(GMT+2)")):
            Capsule.objects.filter(pk=capsule.pk).update(unlock_at=moment)
            self.write(capsule, email=f"{moment.year}{moment.month}@example.com")
            message = self.confirmations[0]
            for body in (message.body, message.alternatives[0].content):
                self.assertIn(text + zone, body)

    def test_mails_speak_the_time_of_the_creator(self):
        late = datetime(2030, 12, 23, 23, 54, tzinfo=UTC)
        for zone, text in (("Africa/Lome", "23 décembre 2030 à 23\u00a0h\u00a054 (GMT)"),
                           ("Asia/Kolkata", "24 décembre 2030 à 5\u00a0h\u00a024 (GMT+5:30)"),
                           ("America/New_York", "23 décembre 2030 à 18\u00a0h\u00a054 (GMT-5)"),
                           ("Mars/Olympus", "24 décembre 2030 à 0\u00a0h\u00a054 (GMT+1)")):
            response = self.create(unlock_at=late.isoformat(), time_zone=zone)
            self.assertEqual(response.status_code, 201)
            self.write(Capsule.objects.get(token=response.json()["token"]))
            self.assertIn(text, self.confirmations[0].body)

    def test_first_visitor_sends_the_mails_once(self):
        capsule, other = self.capsule(), self.capsule()
        self.write(capsule)
        self.assertEqual(self.announce(capsule), 403)
        self.assertEqual(mail.outbox, [])
        self.unlock(capsule)
        self.unlock(other)
        self.assertEqual(self.announce(capsule), 204)
        self.assertCountEqual([m.to[0] for m in mail.outbox], ["tom@example.com", "lea@example.com"])
        cache.clear()
        self.assertEqual(self.announce(capsule), 204)
        self.assertEqual(len(mail.outbox), 2)
        other.refresh_from_db()
        self.assertFalse(other.notification_sent)

    def test_failed_announce_is_silent_and_not_hammered(self):
        capsule = self.capsule()
        self.unlock(capsule)
        with mock.patch("capsules.management.commands.send_unlock_notifications.deliver",
                        side_effect=OSError) as deliver, self.assertLogs("capsules", "ERROR"):
            self.assertEqual(self.announce(capsule), 204)
            self.assertEqual(self.announce(capsule), 204)
        self.assertEqual(deliver.call_count, 1)

    @override_settings(QSTASH_TOKEN="qs", CRON_SECRET="s3cret")
    def test_wakeup_is_booked_for_the_right_second(self):
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.create()  # dans un an : le cron s'en chargera
            urlopen.assert_not_called()
            self.create(unlock_at=self.soon(minutes=10))
            request = urlopen.call_args.args[0]
        capsule = Capsule.objects.latest("pk")
        self.assertEqual(request.full_url, "https://qstash.upstash.io/v2/publish/"
                                           "https://voeux12.test/api/cron/wake/")
        delay = int(request.get_header("Upstash-not-before")) - capsule.unlock_at.timestamp()
        self.assertTrue(5 <= delay <= 6, delay)
        self.assertEqual(request.get_header("Upstash-forward-authorization"), "Bearer s3cret")
        self.assertNotIn(capsule.token, f"{request.full_url}{request.header_items()}")

    @override_settings(QSTASH_TOKEN="qs", CRON_SECRET="s3cret")
    def test_daily_cron_books_the_day_and_wakeups_do_not(self):
        near, far = self.capsule(), self.capsule()
        Capsule.objects.filter(pk=near.pk).update(unlock_at=self.soon(hours=20))
        Capsule.objects.filter(pk=far.pk).update(unlock_at=self.soon(days=3))
        auth = {"HTTP_AUTHORIZATION": "Bearer s3cret"}
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertEqual(self.client.get("/api/cron/notifications/").status_code, 403)
            self.assertEqual(self.client.get("/api/cron/wake/").status_code, 403)
            self.assertEqual(self.client.get("/api/cron/wake/", **auth).status_code, 200)
            urlopen.assert_not_called()
            self.assertEqual(self.client.get("/api/cron/notifications/", **auth).status_code, 200)
            self.assertEqual(urlopen.call_count, 1)

    @override_settings(QSTASH_TOKEN="qs", CRON_SECRET="s3cret")
    def test_scheduler_down_never_blocks_a_creation(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError), \
                self.assertLogs("capsules", "ERROR"):
            self.assertEqual(self.create(unlock_at=self.soon(minutes=10)).status_code, 201)


class HostingTests(Base):
    """Ce dont dépend un hébergement sans disque ni cron, comme Vercel."""

    @override_settings(STORAGES={
        "default": {"BACKEND": "capsules.storage.DatabaseStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    })
    def test_media_live_in_the_database(self):
        capsule = self.capsule()
        audio = SimpleUploadedFile("voix.webm", WEBM, "audio/webm")
        response = self.write(capsule, photo=photo(), audio=audio, audio_duration=5)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(StoredFile.objects.count(), 2)
        voice = Media.objects.get(kind="audio")
        url = f"/api/capsules/{capsule.token}/media/{voice.id}/"
        self.assertEqual(self.client.get(url).status_code, 403)
        self.unlock(capsule)
        self.assertEqual(b"".join(self.client.get(url)), WEBM)
        part = self.client.get(url, headers={"Range": "bytes=2-5"})
        self.assertEqual((part.status_code, part.content), (206, WEBM[2:6]))
        with self.captureOnCommitCallbacks(execute=True):
            Contribution.objects.get().delete()
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_nobody_is_marked_notified_without_smtp(self):
        capsule = self.capsule()
        self.write(capsule)
        self.unlock(capsule)
        console = "django.core.mail.backends.console.EmailBackend"
        with override_settings(EMAIL_BACKEND=console), self.assertRaises(CommandError):
            call_command("send_unlock_notifications", stdout=io.StringIO())
        self.assertIsNone(Contribution.objects.get().notified_at)
        call_command("send_unlock_notifications", stdout=io.StringIO())
        self.assertEqual(len(mail.outbox), 2)

    def test_cron_route_needs_its_secret(self):
        capsule = self.capsule()
        self.write(capsule)
        self.unlock(capsule)
        url, good = "/api/cron/notifications/", {"Authorization": "Bearer s3cret"}
        with override_settings(CRON_SECRET=""):
            self.assertEqual(self.client.get(url, headers={"Authorization": "Bearer "}).status_code, 403)
        with override_settings(CRON_SECRET="s3cret"):
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(mail.outbox, [])
            self.assertEqual(self.client.get(url, headers=good).status_code, 200)
            self.assertEqual(self.client.get(url, headers=good).status_code, 200)
        self.assertEqual(len(mail.outbox), 2)


class PageTests(Base):
    def test_share_preview_is_escaped(self):
        token = self.create(title='<script>"x').json()["token"]
        page = self.client.get(f"/?c={token}")
        self.assertIn("&lt;script&gt;&quot;x", page.text)
        self.assertNotIn('<script>"x', page.text)
        self.assertNotRegex(page.text, r"%[A-Z_]+%")
        self.assertIn("default-src 'self'", page["Content-Security-Policy"])

    def test_service_worker(self):
        response = self.client.get("/sw.js")
        self.assertNotIn("__BUILD__", response.text)
        self.assertIn("javascript", response["Content-Type"])
        # Chaque fichier mis en cache existe : un seul manquant bloquerait l'installation.
        self.assert_assets(response.text, 20)

    def test_page_assets_exist(self):
        self.assert_assets(self.client.get("/").text, 8)

    def assert_assets(self, text, at_least):
        paths = re.findall(r'"/([^"?#]+\.\w+)"', text)
        self.assertGreaterEqual(len(paths), at_least)
        for path in paths:  # hors de /static/, Vercel ne les servirait pas
            self.assertTrue(path.startswith("static/"), path)
            self.assertTrue(finders.find(path.removeprefix("static/")), path)
