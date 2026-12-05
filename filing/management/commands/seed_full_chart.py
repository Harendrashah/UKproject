from django.core.management.base import BaseCommand

from filing.chart_full import CHART
from filing.management.commands.seed_chart import CHART as STARTER
from filing.models import Account, TrialBalanceLine


class Command(BaseCommand):
    help = "Load the full chart of accounts (P001.., B001..). Removes the 13 starter accounts only if no trial balance uses them."

    def handle(self, *a, **kw):
        for pos, (code, name, section, heading, flag, bs) in enumerate(CHART, start=1):
            Account.objects.update_or_create(code=code, defaults=dict(
                name=name, group=section[:40], section=section, position=pos, is_balance_sheet=bs,
                tax_flag=flag, heading_frs105=heading))
        removed = kept = 0
        for code, *_ in STARTER:
            if TrialBalanceLine.objects.filter(code=code).exists():
                kept += 1
            else:
                removed += Account.objects.filter(code=code).delete()[0]
        self.stdout.write(f"{len(CHART)} accounts loaded; {removed} starter accounts removed; {kept} starter accounts kept because a trial balance uses them")