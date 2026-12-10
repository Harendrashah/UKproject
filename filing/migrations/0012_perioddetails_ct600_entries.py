from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("filing", "0011_accountant")]
    operations = [
        migrations.AddField(model_name="perioddetails", name="ct600_entries",
                            field=models.JSONField(blank=True, default=dict)),
    ]
