from django.db import models


class Taxpayer(models.Model):
    class Marital(models.TextChoices):
        SINGLE = "single"
        MARRIED = "married"
        CIVIL_PARTNER = "civil_partner"
        OTHER = "other"

    name = models.CharField(max_length=200)
    date_of_birth = models.DateField()
    address = models.TextField()
    utr = models.CharField(max_length=10)
    nino = models.CharField(max_length=9)
    marital_status = models.CharField(max_length=14, choices=Marital.choices, default=Marital.SINGLE)
    client_code = models.CharField(max_length=20, blank=True, default="")
    privacy = models.CharField(max_length=10, default="public")          # public | private
    client_status = models.CharField(max_length=10, default="client")    # client | prospect | former
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["nino"], name="unique_nino")]


class TaxYear(models.Model):
    class Region(models.TextChoices):
        ENGLAND_NI = "england_ni", "England or Northern Ireland"
        WALES = "wales", "Wales"
        SCOTLAND = "scotland", "Scotland"

    class Status(models.TextChoices):
        DRAFT = "draft"
        NEEDS_ATTENTION = "needs_attention"

    taxpayer = models.ForeignKey(Taxpayer, on_delete=models.CASCADE, related_name="tax_years")
    start_year = models.PositiveSmallIntegerField()          # 2025 means 6 April 2025 to 5 April 2026
    region = models.CharField(max_length=12, choices=Region.choices, default=Region.ENGLAND_NI)
    mtd_in_scope = models.BooleanField(default=False)        # TP.3: in Making Tax Digital for this year
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    student_loan_plan = models.CharField(max_length=8, default="none")        # none | plan1 | plan2 | plan4
    postgraduate_loan = models.BooleanField(default=False)
    use_trading_allowance = models.BooleanField(default=False)
    payments_on_account_made = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    blind_person = models.BooleanField(default=False)
    use_property_allowance = models.BooleanField(default=False)
    cgt_all_after_30_oct = models.BooleanField(default=False)   # 2024-25: every disposal on or after 30 Oct 2024
    marriage_allowance = models.CharField(max_length=8, default="none")   # none | giver | receiver
    cgt_loss_carried_forward = models.DecimalField(max_digits=14, decimal_places=2, default=0)   # unused capital losses after the last successful calculation

    class Meta:
        constraints = [models.UniqueConstraint(fields=["taxpayer", "start_year"], name="one_record_per_year")]
        ordering = ["-start_year"]

    @property
    def label(self):
        return f"{self.start_year}-{str(self.start_year + 1)[2:]}"


class IncomeEntry(models.Model):
    tax_year = models.ForeignKey(TaxYear, on_delete=models.CASCADE, related_name="entries")
    type = models.CharField(max_length=24)
    description = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_deducted = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]



class TaxPayment(models.Model):
    """A payment of tax already made for a tax year (date and amount), typed in by hand. Nothing is sent to HMRC."""
    tax_year = models.ForeignKey(TaxYear, on_delete=models.CASCADE, related_name="payments")
    paid_on = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["paid_on", "id"]


class RuleSet(models.Model):
    """One row of tax rates for one kind of rule and one tax year. Edited by an Admin; the calculations read it, never a code constant."""
    kind = models.CharField(max_length=20)          # income_tax | nic | student_loan | blind_allowance | hicbc | cgt
    start_year = models.PositiveSmallIntegerField()  # tax year start, 2025 = 2025-26
    values = models.JSONField(default=dict)
    source = models.CharField(max_length=500, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    confirmed = models.BooleanField(default=False)   # an Admin checked the values against the source; unconfirmed rows block calculations
    version = models.PositiveIntegerField(default=1)
    history = models.JSONField(default=list, blank=True)   # earlier versions, newest last
    updated_by = models.CharField(max_length=150, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("kind", "start_year")
        ordering = ["kind", "-start_year"]