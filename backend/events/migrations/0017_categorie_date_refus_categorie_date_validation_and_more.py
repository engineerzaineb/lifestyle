import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0016_event_image_url'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='categorie',
            name='date_refus',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='categorie',
            name='date_validation',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='categorie',
            name='validee_par',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='categories_validees', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='event',
            name='date_annulation',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='event',
            name='date_publication',
            field=models.DateTimeField(blank=True, help_text='Première mise en ligne', null=True),
        ),
        migrations.AddField(
            model_name='event',
            name='date_refus',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='event',
            name='date_soumission',
            field=models.DateTimeField(blank=True, help_text='Envoi à la validation', null=True),
        ),
        migrations.AddField(
            model_name='event',
            name='date_validation',
            field=models.DateTimeField(blank=True, help_text='Acceptation par un admin', null=True),
        ),
        migrations.AddField(
            model_name='event',
            name='motif_annulation',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='event',
            name='refuse_par',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='evenements_refuses', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='notification',
            name='lue_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='notification',
            name='vue',
            field=models.BooleanField(default=False),
        ),
        migrations.AddIndex(
            model_name='notification',
            index=models.Index(fields=['user', '-created_at'], name='events_noti_user_id_002dbc_idx'),
        ),
    ]
