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
            name='PricePrediction',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('predicted_price_min', models.DecimalField(decimal_places=2, max_digits=12)),
                ('predicted_price_max', models.DecimalField(decimal_places=2, max_digits=12)),
                ('point_estimate', models.DecimalField(decimal_places=2, max_digits=12)),
                ('features', models.JSONField(blank=True, default=dict)),
                ('model_version', models.CharField(blank=True, max_length=100)),
                ('is_stub_result', models.BooleanField(default=True, help_text='True until a trained model file exists — see ml.py. Falls back to a documented heuristic.')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('listing', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='price_predictions', to='listings.listing')),
                ('requested_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='price_predictions', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='priceprediction',
            index=models.Index(fields=['listing', '-created_at'], name='pricing_pri_listing_ad5064_idx'),
        ),
    ]
