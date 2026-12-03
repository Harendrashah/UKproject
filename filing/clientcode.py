"""Client codes like ACM001: three letters from the name plus a running number, unique across companies and people."""
import re


def make_code(name):
    from .models import Company
    from personal.models import Taxpayer
    letters = re.sub(r"[^A-Z0-9]", "", (name or "").upper())
    prefix = (letters + "XXX")[:3]
    used = set(Company.objects.filter(client_code__startswith=prefix).values_list("client_code", flat=True))
    used |= set(Taxpayer.objects.filter(client_code__startswith=prefix).values_list("client_code", flat=True))
    n = 1
    while f"{prefix}{n:03d}" in used:
        n += 1
    return f"{prefix}{n:03d}"