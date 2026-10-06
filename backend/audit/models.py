"""
Admin audit log — who did what to whom, and when.

Staff can ban users, approve identities and take listings down. When a
user disputes one of those decisions, or an admin account is misused,
"which admin did this and why" has to be answerable from a record that
the action itself wrote, not from memory. Rows are append-only: nothing
in the app updates or deletes them.
"""

import uuid

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="audit_entries"
    )
    # Dotted verb, e.g. "user.suspend", "listing.reject", "verification.approve".
    action = models.CharField(max_length=50, db_index=True)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=64, db_index=True)
    # A readable label captured at the time — the target may later be
    # renamed or deleted, and the log must still say what it was.
    target_label = models.CharField(max_length=255)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor} {self.action} {self.target_label}"
