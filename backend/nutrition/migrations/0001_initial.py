import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("listings", "0004_listingvideo"),
    ]

    operations = [
        migrations.CreateModel(
            name="DietPlan",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("source", models.CharField(choices=[("STANDALONE", "Health Center (standalone)"), ("LISTING", "Auto-generated at listing creation")], default="STANDALONE", max_length=12)),
                ("animal_type", models.CharField(choices=[("COW", "Cow"), ("GOAT", "Goat"), ("SHEEP", "Sheep"), ("CAMEL", "Camel"), ("BUFFALO", "Buffalo"), ("OTHER", "Other")], max_length=10)),
                ("breed", models.CharField(blank=True, max_length=100)),
                ("age_months", models.PositiveIntegerField()),
                ("weight_kg", models.DecimalField(decimal_places=2, max_digits=6)),
                ("purpose", models.CharField(choices=[("DAIRY", "Dairy"), ("MEAT", "Meat"), ("BREEDING", "Breeding"), ("QURBANI", "Qurbani")], max_length=10)),
                ("health_status", models.CharField(choices=[("HEALTHY", "Healthy"), ("UNDERWEIGHT", "Underweight"), ("RECOVERING", "Recovering from illness"), ("UNKNOWN", "Not sure")], default="HEALTHY", max_length=12)),
                ("dry_matter_intake_kg", models.DecimalField(decimal_places=2, max_digits=6)),
                ("green_fodder_kg", models.DecimalField(decimal_places=2, max_digits=6)),
                ("dry_fodder_kg", models.DecimalField(decimal_places=2, max_digits=6)),
                ("concentrate_kg", models.DecimalField(decimal_places=2, max_digits=6)),
                ("water_liters", models.DecimalField(decimal_places=2, max_digits=6)),
                ("expected_weight_gain_kg_per_month", models.DecimalField(decimal_places=2, max_digits=5)),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("listing", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="diet_plans", to="listings.listing")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="diet_plans", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="dietplan",
            index=models.Index(fields=["user", "-created_at"], name="nutrition_d_user_id_5f5c8a_idx"),
        ),
    ]
