# Merges the Buyer and Seller roles into a single Trader role — real
# marketplaces (OLX, Daraz, eBay) don't split a user's account by which
# side of a transaction they're on; one account both buys and sells.
# CNIC verification remains, but is no longer tied to picking "Seller"
# at signup — see users/serializers.py.

from django.db import migrations, models


def migrate_buyer_seller_to_trader(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.filter(role__in=["BUYER", "SELLER"]).update(role="TRADER")


def reverse_trader_to_buyer(apps, schema_editor):
    # Irreversible by nature (we can't know which TRADER accounts used to
    # be BUYER vs SELLER) — best effort: send them all back to BUYER.
    User = apps.get_model("users", "User")
    User.objects.filter(role="TRADER").update(role="BUYER")


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0002_alter_user_cnic_document_alter_user_pvmc_document'),
    ]

    operations = [
        migrations.RunPython(migrate_buyer_seller_to_trader, reverse_trader_to_buyer),
        migrations.AlterField(
            model_name='user',
            name='role',
            field=models.CharField(
                choices=[('TRADER', 'Trader (Buy & Sell)'), ('VET', 'Veterinarian'), ('ADMIN', 'Admin')],
                default='TRADER',
                max_length=10,
            ),
        ),
    ]
