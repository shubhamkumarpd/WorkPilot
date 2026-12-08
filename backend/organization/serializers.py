from rest_framework import serializers

from .models import Department, Designation


class CaseInsensitiveUniqueMixin:
    """Rejects a duplicate of `unique_field` that differs only by letter case."""

    unique_field = ""

    def _check_unique(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        qs = self.Meta.model.objects.filter(**{f"{self.unique_field}__iexact": value})
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Already exists.")
        return value


class DepartmentSerializer(CaseInsensitiveUniqueMixin, serializers.ModelSerializer):
    unique_field = "name"

    class Meta:
        model = Department
        fields = ["id", "name", "description", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        return self._check_unique(value)


class DesignationSerializer(CaseInsensitiveUniqueMixin, serializers.ModelSerializer):
    unique_field = "title"
    level = serializers.IntegerField(min_value=1, max_value=20, default=1)

    class Meta:
        model = Designation
        fields = ["id", "title", "level", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_title(self, value):
        return self._check_unique(value)
