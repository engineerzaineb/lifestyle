from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0015_event_public_adultes_event_public_enfants_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='event',
            name='image_url',
            field=models.URLField(blank=True, help_text="Lien externe vers l'image de couverture"),
        ),
    ]
