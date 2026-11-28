from django.db import migrations, models
class Migration(migrations.Migration):

    dependencies = [
        ("personal", "0002_taxyear_payments_on_account_made_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="taxyear",
            name="blind_person",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="taxyear",
            name="marriage_allowance",
            field=models.CharField(default="none", max_length=8),
        ),
    ]