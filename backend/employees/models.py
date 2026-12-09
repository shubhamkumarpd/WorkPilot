from django.conf import settings
from django.db import models, transaction
from django.db.models.functions import Lower


class Status(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class Employee(models.Model):
    # Generated automatically as EMP-0001, EMP-0002, ... (never edited by hand)
    employee_id = models.CharField(max_length=20, unique=True, null=True, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="employee"
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    work_email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    date_of_joining = models.DateField()
    department = models.ForeignKey(
        "organization.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="employees"
    )
    designation = models.ForeignKey(
        "organization.Designation", null=True, blank=True, on_delete=models.PROTECT, related_name="employees"
    )
    manager = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="reports"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["employee_id"]
        constraints = [models.UniqueConstraint(Lower("work_email"), name="uniq_employee_email_ci")]

    def __str__(self):
        return f"{self.employee_id} {self.first_name} {self.last_name}".strip()

    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)
            if not self.employee_id:
                self.employee_id = f"EMP-{self.pk:04d}"
                super().save(update_fields=["employee_id"])
            # A person who is no longer active must not be able to log in.
            if self.user_id and self.user.is_active != (self.status == Status.ACTIVE):
                self.user.is_active = self.status == Status.ACTIVE
                self.user.save(update_fields=["is_active"])
