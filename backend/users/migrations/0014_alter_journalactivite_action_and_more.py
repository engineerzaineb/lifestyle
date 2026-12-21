from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0013_journalactivite'),
    ]

    operations = [
        migrations.AlterField(
            model_name='journalactivite',
            name='action',
            field=models.CharField(choices=[('cree', 'Créé'), ('propose', 'Proposé'), ('modifie', 'Modifié'), ('supprime', 'Supprimé'), ('soumis', 'Soumis à validation'), ('valide', 'Accepté'), ('refuse', 'Refusé'), ('publie', 'Publié'), ('annule', 'Annulé'), ('archive', 'Archivé'), ('reactive', 'Réactivé'), ('attribue', 'Attribué'), ('retire', 'Retiré'), ('promu', 'Promu organisateur'), ('retrograde', 'Statut organisateur retiré'), ('desactive', 'Compte désactivé'), ('active', 'Compte réactivé'), ('paye', 'Payé'), ('echoue', 'Échoué'), ('rembourse', 'Remboursé')], max_length=20),
        ),
        migrations.AlterField(
            model_name='journalactivite',
            name='type_cible',
            field=models.CharField(choices=[('evenement', 'Événement'), ('categorie', 'Catégorie'), ('pack', 'Pack'), ('abonnement', 'Abonnement'), ('organisateur', 'Organisateur'), ('utilisateur', 'Utilisateur'), ('paiement', 'Paiement')], max_length=20),
        ),
    ]
