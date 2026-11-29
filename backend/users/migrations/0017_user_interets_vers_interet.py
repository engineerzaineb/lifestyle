from django.db import migrations, models


class Migration(migrations.Migration):
    """Étape 3 : l'utilisateur est relié à ses centres d'intérêt (Interet) et non plus directement aux catégories."""

    dependencies = [
        ('users', '0016_convertir_centres_interet'),
    ]

    operations = [
        migrations.RemoveField(model_name='user', name='interets'),
        migrations.RenameField(model_name='user', old_name='interets_v2', new_name='interets'),
        migrations.AlterField(
            model_name='user',
            name='interets',
            field=models.ManyToManyField(blank=True, related_name='utilisateurs', to='users.interet'),
        ),
    ]
