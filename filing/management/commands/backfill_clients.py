from django.core.management.base import BaseCommand

from filing.clientcode import make_code
from filing.models import Company
from personal.models import Taxpayer


class Command(BaseCommand):
    help = "Give a client ID to every company and person that does not have one yet"

    def handle(self, *a, **kw):
        n = 0
        for model in (Company, Taxpayer):
            for obj in model.objects.filter(client_code="").order_by("id"):
                obj.client_code = make_code(obj.name)
                obj.save(update_fields=["client_code"])
                n += 1
        self.stdout.write(f"{n} client IDs added")