from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("personal", "0004_property"),
    ]

    operations = [
        migrations.AddField(
            model_name="taxyear",
            name="cgt_all_after_30_oct",
            field=models.BooleanField(default=False),
        ),
    ]