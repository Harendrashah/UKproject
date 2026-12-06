from django.db import migrations, models


def seed(apps, schema_editor):
    """Copies the starting rates (frozen in personal/rules_builtin.py) into the table, once."""
    from personal import rules_builtin as B
    from personal.rule_schema import clean, from_builtin
    RuleSet = apps.get_model("personal", "RuleSet")
    sets = (("income_tax", B.RULES), ("nic", B.NIC_RULES), ("student_loan", B.STUDENT_LOAN),
            ("blind_allowance", B.BLIND_PERSONS_ALLOWANCE), ("hicbc", B.HICBC), ("cgt", B.CGT))
    for kind, table in sets:
        for year, obj in table.items():
            values = clean(kind, {k: (str(v) if not isinstance(v, (bool, list)) else v) for k, v in from_builtin(kind, obj).items()}
                           if kind != "income_tax" else _income_tax_values(obj))
            notes = "\n".join(obj.review_notes) if kind == "income_tax" else ""
            RuleSet.objects.update_or_create(kind=kind, start_year=year, defaults={
                "values": values, "source": B.SRC, "notes": notes, "confirmed": True, "updated_by": "starting values"})


def _income_tax_values(obj):
    from personal.rule_schema import from_builtin
    v = from_builtin("income_tax", obj)
    out = {k: (str(x) if k != "scottish_bands" else None) for k, x in v.items()}
    out["scottish_bands"] = [{"name": b["name"], "upper": None if b["upper"] is None else str(b["upper"]), "rate": str(b["rate"])} for b in v["scottish_bands"]]
    return out


class Migration(migrations.Migration):

    dependencies = [
        ("personal", "0006_taxpayer_client_code_taxpayer_client_status_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="RuleSet",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(max_length=20)),
                ("start_year", models.PositiveSmallIntegerField()),
                ("values", models.JSONField(default=dict)),
                ("source", models.CharField(blank=True, default="", max_length=500)),
                ("notes", models.TextField(blank=True, default="")),
                ("confirmed", models.BooleanField(default=False)),
                ("version", models.PositiveIntegerField(default=1)),
                ("history", models.JSONField(blank=True, default=list)),
                ("updated_by", models.CharField(blank=True, default="", max_length=150)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["kind", "-start_year"],
                "unique_together": {("kind", "start_year")},
            },
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]