from rest_framework import filters, viewsets

from accounts.permissions import IsAdminOrHRWriteOrReadOnly

from .models import Department, Designation
from .serializers import DepartmentSerializer, DesignationSerializer


class SoftDeleteModelViewSet(viewsets.ModelViewSet):
    """Everyone logged in can read; only Admin/HR can write.
    DELETE deactivates the row instead of removing it, so no data is lost."""

    permission_classes = [IsAdminOrHRWriteOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]

    def get_queryset(self):
        qs = super().get_queryset()
        active = self.request.query_params.get("is_active")
        if active in ("true", "false"):
            qs = qs.filter(is_active=active == "true")
        return qs

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


class DepartmentViewSet(SoftDeleteModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]


class DesignationViewSet(SoftDeleteModelViewSet):
    queryset = Designation.objects.all()
    serializer_class = DesignationSerializer
    search_fields = ["title"]
    ordering_fields = ["level", "title", "created_at"]
