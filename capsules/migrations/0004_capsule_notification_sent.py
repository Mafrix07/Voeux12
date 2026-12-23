from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("capsules", "0003_storedfile")]

    operations = [
        migrations.AddField(
            model_name="capsule",
            name="notification_sent",
            field=models.BooleanField(
                db_default=False, default=False, editable=False, verbose_name="ouverture annoncée"),
        ),
    ]
