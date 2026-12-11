from django.db import migrations

# Starting values until the company's own policy is confirmed. HR can change them through the API.
DEFAULTS = [("Casual Leave", 12), ("Sick Leave", 12)]


def add_defaults(apps, schema_editor):
    LeaveType = apps.get_model("leave", "LeaveType")
    for name, quota in DEFAULTS:
        if not LeaveType.objects.filter(name__iexact=name).exists():
            LeaveType.objects.create(name=name, annual_quota=quota)


class Migration(migrations.Migration):
    dependencies = [("leave", "0001_initial")]
    operations = [migrations.RunPython(add_defaults, migrations.RunPython.noop)]
