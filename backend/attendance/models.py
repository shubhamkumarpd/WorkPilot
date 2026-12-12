from django.db import models


class AttendanceRecord(models.Model):
    """One check-in / check-out pair per employee per day. Times always come from the server clock."""

    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, related_name="attendance")
    date = models.DateField(db_index=True)  # local calendar day of the check-in
    check_in = models.DateTimeField()
    check_out = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)  # set when HR corrects a record
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "date"], name="uniq_attendance_employee_date"),
            models.CheckConstraint(
                condition=models.Q(check_out__isnull=True) | models.Q(check_out__gte=models.F("check_in")),
                name="attendance_out_after_in",
            ),
        ]

    def __str__(self):
        return f"{self.employee.employee_id} {self.date}"

    @property
    def worked_minutes(self):
        if self.check_out is None:
            return None
        return int((self.check_out - self.check_in).total_seconds() // 60)
