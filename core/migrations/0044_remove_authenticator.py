from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0043_durable_password_recovery")]

    operations = [migrations.DeleteModel(name="Authenticator")]
