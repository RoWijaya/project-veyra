from django.db import migrations, models
from django.db.models import Count
from django.db.models.functions import Lower


def reject_case_insensitive_duplicates(apps, schema_editor):
    user_model = apps.get_model("core", "User")
    duplicates = (
        user_model.objects.using(schema_editor.connection.alias)
        .annotate(normalized_email=Lower("email"))
        .values("normalized_email")
        .annotate(total=Count("pk"))
        .filter(total__gt=1)
    )
    if duplicates.exists():
        raise RuntimeError(
            "Cannot enforce case-insensitive email uniqueness while duplicate accounts exist. "
            "Resolve the conflicts without deleting accounts, then retry this migration."
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0045_postgresql_database_audit")]

    operations = [
        migrations.RunPython(
            reject_case_insensitive_duplicates,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                models.functions.Lower("email"), name="user_email_ci_unique"
            ),
        ),
    ]
