from django.db import models


class Standard(models.TextChoices):
    FRS105 = "FRS105", "FRS 105"
    FRS102_1A = "FRS102_1A", "FRS 102 Section 1A"


class Account(models.Model):
    """Chart of accounts (TB.3). Every TB line must belong to it, so no mapping step."""
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=200)
    group = models.CharField(max_length=40)
    # Statutory heading / iXBRL tag per standard. Filled from the versioned rules table later.
    heading_frs105 = models.CharField(max_length=200, blank=True)
    heading_frs102_1a = models.CharField(max_length=200, blank=True)
    ixbrl_tag = models.CharField(max_length=200, blank=True)
    tax_flag = models.CharField(max_length=30, blank=True)  # allowable, disallowable, depreciation, capital...
    is_balance_sheet = models.BooleanField(default=False)
    section = models.CharField(max_length=80, blank=True, default="")   # group heading shown on the trial balance screen
    position = models.PositiveIntegerField(default=0)                   # order on the trial balance screen

    class Meta:
        ordering = ["position", "code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class Company(models.Model):
    name = models.CharField(max_length=200)
    number = models.CharField(max_length=8, unique=True)   # Companies House number
    utr = models.CharField(max_length=10)
    registered_address = models.TextField()
    incorporation_date = models.DateField()
    directors = models.JSONField(default=list)
    standard = models.CharField(max_length=12, choices=Standard.choices)
    is_dormant = models.BooleanField(default=False)
    associated_companies = models.PositiveSmallIntegerField(default=0)
    client_code = models.CharField(max_length=20, blank=True, default="")
    privacy = models.CharField(max_length=10, default="public")          # public | private
    client_status = models.CharField(max_length=10, default="client")    # client | prospect | former
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)


class Period(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        PROCESSING = "processing"
        NEEDS_ATTENTION = "needs_attention"

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="periods")
    start = models.DateField()
    end = models.DateField()
    prior_period = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    is_first_period = models.BooleanField(default=False)
    standard = models.CharField(max_length=12, choices=Standard.choices)
    currency = models.CharField(max_length=3, default="GBP")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    snapshot_id = models.CharField(max_length=64, blank=True)  # set when frozen later
    # TB.5: documented resolution lets Proceed pass despite an opening mismatch
    opening_resolution = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        ordering = ["-end"]


class TrialBalance(models.Model):
    """One row per saved version; the latest is current (TB.9, TB.11)."""
    period = models.ForeignKey(Period, on_delete=models.CASCADE, related_name="trial_balances")
    version = models.PositiveIntegerField()
    source = models.CharField(max_length=10, default="screen")  # screen | upload
    created_by = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("period", "version")
        ordering = ["-version"]


class TrialBalanceLine(models.Model):
    trial_balance = models.ForeignKey(TrialBalance, on_delete=models.CASCADE, related_name="lines")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=200, blank=True)
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    prior_year = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)


class Declaration(models.Model):
    """Captured at Proceed (TB.10). Voided if the TB changes before submission (TB.11)."""
    period = models.ForeignKey(Period, on_delete=models.CASCADE, related_name="declarations")
    trial_balance = models.ForeignKey(TrialBalance, on_delete=models.PROTECT)
    name = models.CharField(max_length=200)
    role = models.CharField(max_length=20)  # director | authorised_agent
    wording = models.TextField()
    declared_at = models.DateTimeField(auto_now_add=True)
    voided_at = models.DateTimeField(null=True, blank=True)


class SavedComputation(models.Model):
    """Latest tax computation for a period. Closing pool values become the next period's opening values."""
    period = models.OneToOneField(Period, on_delete=models.CASCADE, related_name="saved_computation")
    trial_balance_version = models.PositiveIntegerField()
    total_tax = models.DecimalField(max_digits=14, decimal_places=2)
    closing_main = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)     # null = pools not used
    closing_special = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    losses_carried_forward = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    saved_at = models.DateTimeField(auto_now=True)


class AccountsNotes(models.Model):
    """Notes and directors' confirmations the micro-entity accounts need. Null = not answered yet (blocks filing)."""
    period = models.OneToOneField(Period, on_delete=models.CASCADE, related_name="accounts_notes")
    average_employees = models.PositiveIntegerField(null=True, blank=True)
    no_advances_to_directors = models.BooleanField(null=True, blank=True)
    no_off_balance_sheet = models.BooleanField(null=True, blank=True)
    audit_exemption_claimed = models.BooleanField(null=True, blank=True)
    directors_acknowledge = models.BooleanField(null=True, blank=True)
    micro_regime_applied = models.BooleanField(null=True, blank=True)
    approved_on = models.DateField(null=True, blank=True)
    signing_director = models.CharField(max_length=200, blank=True)
    entries = models.JSONField(default=dict, blank=True)   # note screens: statutory / directors_advances / commitments / employees_comparative
    updated_at = models.DateTimeField(auto_now=True)


class PeriodDetails(models.Model):
    """Per-period facts shown on the Details tab. Blank = not entered yet."""
    period = models.OneToOneField(Period, on_delete=models.CASCADE, related_name="details")
    accountant_name = models.CharField(max_length=200, blank=True, default="")
    accountant_address = models.TextField(blank=True, default="")
    trading_status = models.CharField(max_length=12, blank=True, default="")   # trading | never_traded | dormant | "" (not answered)
    wound_up = models.BooleanField(default=False)                              # company is being wound up
    incorporated_in = models.CharField(max_length=20, blank=True, default="")  # england_and_wales | wales | scotland | northern_ireland | ""
    company_secretary = models.CharField(max_length=200, blank=True, default="")
    directors = models.JSONField(default=list, blank=True)                     # [{name, appointed, resigned, gender}], empty = use the company record
    contents = models.JSONField(default=dict, blank=True)                      # which optional parts to include, e.g. {"cover_sheet": true}
    manual_status = models.CharField(max_length=20, blank=True, default="")    # own progress note: in_progress | awaiting_approval | approved | "" (does not affect filing checks)
    wording = models.JSONField(default=dict, blank=True)                       # custom text for cover_sheet / directors_report / accountants_report
    filing_record = models.JSONField(default=dict, blank=True)                 # filing outcomes recorded by hand (nothing is sent from here yet)
    ct600_entries = models.JSONField(default=dict, blank=True)                 # CT600 boxes typed by hand: {"480": "1200.00"}; calculated boxes are never stored here
    updated_at = models.DateTimeField(auto_now=True)


class Accountant(models.Model):
    """A practice-level accountant that can be chosen on the Details tab. Only an Admin can add, change or remove one."""
    name = models.CharField(max_length=200, unique=True)
    address = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
