from .models import AuditLog


def record(actor, action, target, details=None):
    """Appends one audit entry. `target` is any model instance."""
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=target._meta.model_name,
        target_id=str(target.pk),
        target_label=str(target)[:255],
        details=details or {},
    )
