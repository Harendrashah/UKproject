from django.db import migrations


def seed(apps, schema_editor):
    """Copies the two enacted Corporation Tax rate rows (frozen in filing/tax.py DEFAULT_RULES) into the rates table, once."""
    from filing.tax import DEFAULT_RULES
    from personal.rule_schema import clean
    RuleSet = apps.get_model("personal", "RuleSet")
    for r in DEFAULT_RULES:
        if r.flat:
            raw = {"flat": True, "main_rate": str(r.main_rate)}
        else:
            raw = {"flat": False, "main_rate": str(r.main_rate), "small_rate": str(r.small_rate), "lower_limit": str(r.lower_limit),
                   "upper_limit": str(r.upper_limit), "mr_fraction": str(r.mr_fraction)}
        RuleSet.objects.update_or_create(kind="corporation_tax", start_year=r.fy_start.year, defaults={
            "values": clean("corporation_tax", raw), "source": "https://www.gov.uk/corporation-tax-rates", "notes": "",
            "confirmed": True, "updated_by": "starting values"})


class Migration(migrations.Migration):
    dependencies = [("personal", "0007_ruleset")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]