from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("personal", "0011_taxyear_cgt_loss_carried_forward"),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxPayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("paid_on", models.DateField()),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("note", models.CharField(blank=True, max_length=200)),
                ("tax_year", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="payments", to="personal.taxyear")),
            ],
            options={"ordering": ["paid_on", "id"]},
        ),
    ]
