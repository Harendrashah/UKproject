from rest_framework import serializers
from .entries import valid_nino
from .models import TaxYear, Taxpayer
# from .rules import RULES


class TaxpayerSerializer(serializers.ModelSerializer):
    nino = serializers.CharField(max_length=20)   # spaces allowed on input; stored as 9 characters

    class Meta:
        model = Taxpayer
        fields = "__all__"
        read_only_fields = ["id", "created_at", "client_code", "privacy", "client_status"]

    def create(self, validated):
        from filing.clientcode import make_code
        validated["client_code"] = make_code(validated.get("name"))
        return super().create(validated)

    def validate_nino(self, v):
        v = v.replace(" ", "").upper()
        if not valid_nino(v):
            raise serializers.ValidationError("NINO must look like AB123456C (two letters, six digits, one letter A to D).")
        if Taxpayer.objects.filter(nino=v).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError("A taxpayer with this NINO already exists.")
        return v

    def validate_utr(self, v):
        if not (len(v) == 10 and v.isdigit()):
            raise serializers.ValidationError("UTR must be 10 digits.")
        return v

    def validate_date_of_birth(self, v):
        import datetime
        if v >= datetime.date.today():
            raise serializers.ValidationError("Date of birth must be in the past.")
        return v


class TaxYearSerializer(serializers.ModelSerializer):
    label = serializers.CharField(read_only=True)

    class Meta:
        model = TaxYear
        fields = ["id", "taxpayer", "start_year", "label", "region", "mtd_in_scope", "status",
                  "student_loan_plan", "postgraduate_loan", "use_trading_allowance", "payments_on_account_made", "blind_person", "marriage_allowance", "use_property_allowance", "cgt_all_after_30_oct"]
        read_only_fields = ["id", "taxpayer", "status", "label"]

    def validate_student_loan_plan(self, v):
        if v not in ("none", "plan1", "plan2", "plan4"):
            raise serializers.ValidationError("Choose none, plan1, plan2 or plan4. Plan 5 repayments are not supported for these tax years.")
        return v

    def validate_marriage_allowance(self, v):
        if v not in ("none", "giver", "receiver"):
            raise serializers.ValidationError("Choose none, giver or receiver.")
        return v

    def validate_payments_on_account_made(self, v):
        if v < 0:
            raise serializers.ValidationError("Cannot be negative.")
        return v

    def validate_start_year(self, v):
        if not (2021 <= v <= 2025):
            raise serializers.ValidationError("Supported tax years start between 2021 (2021-22) and 2025 (2025-26).")
        return v