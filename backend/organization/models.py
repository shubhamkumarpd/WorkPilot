from django.db import models
from django.db.models.functions import Lower


class Department(models.Model):
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="uniq_department_name_ci")]

    def __str__(self):
        return self.name


class Designation(models.Model):
    title = models.CharField(max_length=100)
    level = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["level", "title"]
        constraints = [models.UniqueConstraint(Lower("title"), name="uniq_designation_title_ci")]

    def __str__(self):
        return self.title
