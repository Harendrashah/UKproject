import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("filing", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="SavedComputation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("trial_balance_version", models.PositiveIntegerField()),
                ("total_tax", models.DecimalField(decimal_places=2, max_digits=14)),
                ("closing_main", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("closing_special", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("losses_carried_forward", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("saved_at", models.DateTimeField(auto_now=True)),
                ("period", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="saved_computation", to="filing.period")),
            ],
        ),
    ]