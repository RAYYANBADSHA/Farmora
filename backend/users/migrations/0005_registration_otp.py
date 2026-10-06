from django.db import migrations, models


def grandfather_existing_users(apps, schema_editor):
    """
    Accounts created before this migration never went through OTP
    verification — without this, every existing user would suddenly be
    unable to log in the moment login starts requiring
    email_verified/phone_verified. Mark them verified as of today; only
    accounts registering from now on go through the OTP flow.
    """
    User = apps.get_model("users", "User")
    User.objects.update(email_verified=True)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0004_alter_user_cnic_document_alter_user_pvmc_document'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='email_verified',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='user',
            name='registration_otp_code',
            field=models.CharField(blank=True, max_length=6, null=True),
        ),
        migrations.AddField(
            model_name='user',
            name='registration_otp_expires_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='user',
            name='registration_otp_channel',
            field=models.CharField(blank=True, max_length=10, null=True),
        ),
        migrations.RunPython(grandfather_existing_users, noop_reverse),
    ]
