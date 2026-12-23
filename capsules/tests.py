import io
import re
import shutil
import tempfile
from datetime import timedelta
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
            MEDIA_ROOT=media, SECURE_SSL_REDIRECT=False, SITE_URL="https://voeux12.test")
        settings.enable()
        self.addCleanup(settings.disable)

    def create(self, **extra):
        data = {"title": "Les 5", "creator_name": "Léa", "creator_email": "Lea@Example.com"}
        return self.client.post("/api/capsules/", data | extra, content_type="application/json")

    def capsule(self):
        return Capsule.objects.get(token=self.create().json()["token"])

    def write(self, capsule, email="tom@example.com", **extra):
        data = {"name": "Tom", "email": email, "q1": SECRET, "q3": "À nous"}
        return self.client.post(f"/api/capsules/{capsule.token}/contributions/", data | extra)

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
                    {"unlock_at": far}, {"website": "spam"}, {"title": "x" * 81}):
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
        for bad in ({"q1": "", "q3": " "}, {"email": "x"}, {"q1": "x" * 3001}, {"website": "s"},
                    {"photo": SimpleUploadedFile("a.jpg", b"<script>")},
                    {"audio": SimpleUploadedFile("a.webm", b"<html>" * 9)},
                    {"audio": SimpleUploadedFile("a.webm", WEBM), "audio_duration": 61},
                    {"audio": SimpleUploadedFile("a.webm", WEBM * 2100)}):
            self.assertEqual(self.write(capsule, **bad).status_code, 400, str(bad)[:80])
        huge = SimpleUploadedFile("a.jpg", b"0" * 6 * 1024 * 1024)
        self.assertEqual(self.write(capsule, photo=huge).status_code, 413)
        self.assertEqual(Contribution.objects.count(), 0)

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
