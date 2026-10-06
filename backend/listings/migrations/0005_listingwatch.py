# Hand-written, matching the project's existing convention for migrations
# authored without a live DB (see docs/NEW_MODULES.md). Before relying on
# this: run `python manage.py makemigrations --check --dry-run` — it
# should report no changes against listings/models.py.

import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0004_listingvideo'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ListingWatch',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('listing', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='watches', to='listings.listing')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='watched_listings', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddIndex(
            model_name='listingwatch',
            index=models.Index(fields=['listing'], name='listings_li_listing_5b9810_idx'),
        ),
        migrations.AddConstraint(
            model_name='listingwatch',
            constraint=models.UniqueConstraint(fields=('listing', 'user'), name='unique_listing_watch'),
        ),
    ]
