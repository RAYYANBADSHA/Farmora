import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('listings', '0005_listingwatch'),
    ]

    operations = [
        migrations.CreateModel(
            name='BuyerPreference',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('budget_min', models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ('budget_max', models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ('family_size', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('purpose', models.CharField(blank=True, choices=[('DAIRY', 'Dairy'), ('MEAT', 'Meat'), ('BREEDING', 'Breeding'), ('QURBANI', 'Qurbani')], max_length=10)),
                ('preferred_animal_type', models.CharField(blank=True, choices=[('COW', 'Cow'), ('GOAT', 'Goat'), ('SHEEP', 'Sheep'), ('CAMEL', 'Camel'), ('BUFFALO', 'Buffalo'), ('OTHER', 'Other')], max_length=10)),
                ('preferred_location', models.CharField(blank=True, max_length=255)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='buyer_preference', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='ListingView',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('viewed_at', models.DateTimeField(auto_now=True)),
                ('listing', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='views', to='listings.listing')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='listing_views', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddIndex(
            model_name='listingview',
            index=models.Index(fields=['user', '-viewed_at'], name='recommendat_user_id_41207e_idx'),
        ),
        migrations.AddIndex(
            model_name='listingview',
            index=models.Index(fields=['listing'], name='recommendat_listing_905a74_idx'),
        ),
        migrations.AddConstraint(
            model_name='listingview',
            constraint=models.UniqueConstraint(fields=('user', 'listing'), name='unique_user_listing_view'),
        ),
    ]
