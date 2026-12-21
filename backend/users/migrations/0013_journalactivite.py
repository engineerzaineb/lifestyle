import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0012_pack_badge_verifie_pack_couleur_pack_essai_jours_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='JournalActivite',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('type_cible', models.CharField(choices=[('evenement', 'Événement'), ('categorie', 'Catégorie'), ('pack', 'Pack'), ('abonnement', 'Abonnement'), ('organisateur', 'Organisateur'), ('utilisateur', 'Utilisateur')], max_length=20)),
                ('action', models.CharField(choices=[('cree', 'Créé'), ('propose', 'Proposé'), ('modifie', 'Modifié'), ('supprime', 'Supprimé'), ('soumis', 'Soumis à validation'), ('valide', 'Accepté'), ('refuse', 'Refusé'), ('publie', 'Publié'), ('annule', 'Annulé'), ('archive', 'Archivé'), ('reactive', 'Réactivé'), ('attribue', 'Attribué'), ('retire', 'Retiré'), ('promu', 'Promu organisateur'), ('retrograde', 'Statut organisateur retiré'), ('desactive', 'Compte désactivé'), ('active', 'Compte réactivé')], max_length=20)),
                ('cible_id', models.PositiveIntegerField(blank=True, null=True)),
                ('cible_nom', models.CharField(blank=True, max_length=200)),
                ('acteur_nom', models.CharField(blank=True, max_length=200)),
                ('concerne_nom', models.CharField(blank=True, max_length=200)),
                ('motif', models.TextField(blank=True, default='')),
                ('details', models.JSONField(blank=True, default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('acteur', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='actions_journalisees', to=settings.AUTH_USER_MODEL)),
                ('concerne', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='journal_concernant', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Entrée du journal',
                'verbose_name_plural': "Journal d'activité",
                'ordering': ['-created_at', '-id'],
                'indexes': [models.Index(fields=['type_cible', 'cible_id'], name='users_journ_type_ci_a4ee34_idx'), models.Index(fields=['concerne', '-created_at'], name='users_journ_concern_3f7281_idx')],
            },
        ),
    ]
