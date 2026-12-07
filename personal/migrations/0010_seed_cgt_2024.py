from django.db import migrations


def seed(apps, schema_editor):
    """2024-25 Capital Gains Tax: other assets 10% / 20% before 30 October 2024 and 18% / 24% from that date; residential property
    18% / 24% all year. Source: HMRC SA108 notes 2025 (checked 7 Dec 2026). The annual exempt amount was 3,000."""
    from personal.rule_schema import clean
    RuleSet = apps.get_model("personal", "RuleSet")
    values = clean("cgt", {"exempt": "3000", "lower": "0.18", "higher": "0.24", "res_lower": "0.18", "res_higher": "0.24",
                           "early_lower": "0.10", "early_higher": "0.20"})
    RuleSet.objects.update_or_create(kind="cgt", start_year=2024, defaults={
        "values": values, "source": "https://assets.publishing.service.gov.uk/media/67e1612564220b68ed6a7009/SA108-Notes-2025.pdf",
        "notes": "Main rates are those from 30 October 2024. The earlier rates apply to other-asset gains before that date.",
        "confirmed": True, "updated_by": "starting values"})


class Migration(migrations.Migration):
    dependencies = [("personal", "0009_seed_allowances")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]