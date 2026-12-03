from rest_framework import serializers
from .models import Company, Period


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = "__all__"
        read_only_fields = ["id", "created_at", "client_code", "privacy", "client_status"]

    def create(self, validated):
        from .clientcode import make_code
        validated["client_code"] = make_code(validated.get("name"))
        return super().create(validated)

    def validate_number(self, v):
        if not (len(v) == 8 and v.isalnum()):
            raise serializers.ValidationError("Companies House number must be 8 characters.")
        return v.upper()

    def validate_utr(self, v):
        if not (len(v) == 10 and v.isdigit()):
            raise serializers.ValidationError("UTR must be 10 digits.")
        return v


class PeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = Period
        fields = "__all__"
        read_only_fields = ["id", "company", "status", "snapshot_id", "currency", "standard"]

    def validate(self, data):
        if data["end"] <= data["start"]:
            raise serializers.ValidationError("Period end must be after start.")
        return data