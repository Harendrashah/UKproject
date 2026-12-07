from django.db import migrations


def seed(apps, schema_editor):
    """The allowances and limits used to be fixed in the code. Copy them, with their old values, into one confirmed row for every
    tax year that already has any rates, so nothing changes for those years. From now on an Admin edits them on the Tax rates screen."""
    RuleSet = apps.get_model("personal", "RuleSet")
    values = {"trading_allowance": "1000.00", "property_allowance": "1000.00", "marriage_transfer": "1260.00", "marriage_reduction_rate": "0.2",
              "poa_min": "1000.00", "poa_source_limit": "0.8", "sl_rate": "0.09", "sl_rate_postgrad": "0.06", "class2_weeks": 52}
    years = set(RuleSet.objects.exclude(kind__in=("allowances", "corporation_tax")).values_list("start_year", flat=True))
    for y in sorted(years):
        RuleSet.objects.update_or_create(kind="allowances", start_year=y, defaults={
            "values": dict(values), "source": "https://www.gov.uk/government/publications/rates-and-allowances-income-tax",
            "notes": "Copied from the values that were fixed in the code before this screen existed.", "confirmed": True,
            "updated_by": "starting values"})


class Migration(migrations.Migration):
    dependencies = [("personal", "0008_seed_corporation_tax")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]