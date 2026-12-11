from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "timestamp", "actor", "actor_username", "action", "entity", "object_id", "object_repr", "changes", "ip_address"]
        read_only_fields = fields
