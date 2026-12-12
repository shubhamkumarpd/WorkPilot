from django.urls import include, path
from rest_framework.routers import SimpleRouter
from rest_framework_simplejwt.views import TokenRefreshView

from accounts import views
from attendance.views import AttendanceViewSet
from audit.views import AuditLogViewSet
from employees.views import EmployeeViewSet
from leave.views import LeaveRequestViewSet, LeaveTypeViewSet
from organization.views import DepartmentViewSet, DesignationViewSet

router = SimpleRouter()
router.register("departments", DepartmentViewSet)
router.register("designations", DesignationViewSet)
router.register("audit-logs", AuditLogViewSet, basename="audit-log")
router.register("leave-types", LeaveTypeViewSet)
router.register("leave-requests", LeaveRequestViewSet, basename="leave-request")
router.register("attendance", AttendanceViewSet, basename="attendance")
router.register("employees", EmployeeViewSet, basename="employee")

urlpatterns = [
    path("api/health/", views.health),
    path("api/auth/login/", views.LoginView.as_view()),
    path("api/auth/refresh/", TokenRefreshView.as_view()),
    path("api/auth/logout/", views.logout),
    path("api/auth/me/", views.me),
    path("api/", include(router.urls)),
    path("api/users/", views.UserListView.as_view()),
]
