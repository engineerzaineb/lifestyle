import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('events', '0018_reservation_date_confirmation_reservation_expire_le_and_more'),
        ('users', '0014_alter_journalactivite_action_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Paiement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('type', models.CharField(choices=[('reservation', 'Réservation'), ('pack', 'Pack organisateur')], max_length=20)),
                ('montant', models.DecimalField(decimal_places=3, help_text='Montant en DT', max_digits=10)),
                ('devise', models.CharField(default='tnd', max_length=3)),
                ('statut', models.CharField(choices=[('en_attente', 'En attente'), ('reussi', 'Réussi'), ('echoue', 'Échoué'), ('expire', 'Expiré'), ('annule', 'Annulé'), ('rembourse', 'Remboursé')], default='en_attente', max_length=12)),
                ('stripe_session_id', models.CharField(blank=True, max_length=255, null=True, unique=True)),
                ('stripe_payment_intent', models.CharField(blank=True, max_length=255)),
                ('checkout_url', models.TextField(blank=True)),
                ('expire_le', models.DateTimeField(blank=True, null=True)),
                ('paye_le', models.DateTimeField(blank=True, null=True)),
                ('rembourse_le', models.DateTimeField(blank=True, null=True)),
                ('erreur', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('pack', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='paiements', to='users.pack')),
                ('reservation', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='paiements', to='events.reservation')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='paiements', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['statut', 'expire_le'], name='paiements_p_statut_9d98da_idx')],
            },
        ),
    ]
