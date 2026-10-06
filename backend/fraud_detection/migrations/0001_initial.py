import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('bidding', '0002_bid_ip_address'),
    ]

    operations = [
        migrations.CreateModel(
            name='FraudAlert',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('anomaly_score', models.FloatField(help_text='Raw IsolationForest decision_function output. More negative = more anomalous.')),
                ('reasons', models.JSONField(blank=True, default=list, help_text="Human-readable flagged signals, e.g. ['5 bids from this IP in 60s', 'successive self-outbidding'].")),
                ('features', models.JSONField(blank=True, default=dict)),
                ('model_version', models.CharField(blank=True, max_length=100)),
                ('is_stub_result', models.BooleanField(default=True)),
                ('status', models.CharField(choices=[('PENDING', 'Pending Review'), ('CONFIRMED', 'Confirmed Fraud'), ('DISMISSED', 'Dismissed (False Positive)')], default='PENDING', max_length=10)),
                ('reviewed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('bid', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='fraud_alert', to='bidding.bid')),
                ('reviewed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_fraud_alerts', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='fraudalert',
            index=models.Index(fields=['status', '-created_at'], name='fraud_detec_status_0abd0b_idx'),
        ),
    ]
