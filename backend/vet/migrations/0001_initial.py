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
            name="VetSlot",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("date", models.DateField()),
                ("start_time", models.TimeField()),
                ("end_time", models.TimeField()),
                ("is_booked", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("vet", models.ForeignKey(limit_choices_to={"role": "VET"}, on_delete=django.db.models.deletion.CASCADE, related_name="vet_slots", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["date", "start_time"],
            },
        ),
        migrations.CreateModel(
            name="Appointment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("animal_type", models.CharField(blank=True, choices=[("COW", "Cow"), ("GOAT", "Goat"), ("SHEEP", "Sheep"), ("CAMEL", "Camel"), ("BUFFALO", "Buffalo"), ("OTHER", "Other")], max_length=10)),
                ("reason", models.TextField(max_length=2000)),
                ("symptom_image", models.ImageField(blank=True, null=True, upload_to="vet/symptoms/")),
                ("status", models.CharField(choices=[("PENDING", "Pending vet confirmation"), ("CONFIRMED", "Confirmed"), ("COMPLETED", "Completed"), ("CANCELLED", "Cancelled"), ("NO_SHOW", "No show")], default="PENDING", max_length=10)),
                ("consultation_fee", models.DecimalField(decimal_places=2, max_digits=10)),
                ("payment_status", models.CharField(choices=[("UNPAID", "Unpaid"), ("PAID", "Paid")], default="UNPAID", max_length=10)),
                ("video_room_id", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("listing", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="vet_appointments", to="listings.listing")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="vet_appointments", to=settings.AUTH_USER_MODEL)),
                ("slot", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="appointment", to="vet.vetslot")),
                ("vet", models.ForeignKey(limit_choices_to={"role": "VET"}, on_delete=django.db.models.deletion.CASCADE, related_name="consultations", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="Prescription",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("diagnosis", models.TextField(max_length=2000)),
                ("treatment", models.TextField(max_length=2000)),
                ("recommendations", models.TextField(blank=True, max_length=2000)),
                ("pdf_file", models.FileField(blank=True, null=True, upload_to="prescriptions/")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("appointment", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="prescription", to="vet.appointment")),
                ("vet", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="issued_prescriptions", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="vetslot",
            constraint=models.UniqueConstraint(fields=("vet", "date", "start_time"), name="one_slot_per_vet_per_start_time"),
        ),
        migrations.AddIndex(
            model_name="vetslot",
            index=models.Index(fields=["vet", "date", "is_booked"], name="vet_vetslot_vet_id_9b6a15_idx"),
        ),
        migrations.AddIndex(
            model_name="appointment",
            index=models.Index(fields=["patient", "status"], name="vet_appoint_patient_1c9d2a_idx"),
        ),
        migrations.AddIndex(
            model_name="appointment",
            index=models.Index(fields=["vet", "status"], name="vet_appoint_vet_id_3e7f4b_idx"),
        ),
    ]
