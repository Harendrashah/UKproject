from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("personal", "0003_allowances"),
    ]

    operations = [
        migrations.AddField(
            model_name="taxyear",
            name="use_property_allowance",
            field=models.BooleanField(default=False),
        ),
    ]