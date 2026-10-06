from django.conf import settings
from django.core.files.storage import FileSystemStorage

# A completely separate storage location from the public MEDIA_ROOT.
# Nothing in urls.py ever exposes PRIVATE_MEDIA_ROOT directly -- files here
# are only reachable through an authenticated, ownership-checked view.
#
# WHY THIS IS A FUNCTION AND NOT A MODULE-LEVEL INSTANCE:
#
# Passing an *instance* to FileField(storage=...) makes Django serialise
# that instance into every migration that touches the field -- including
# the absolute `location` path of whatever machine ran makemigrations:
#
#     storage=FileSystemStorage(location='/home/someone/farmora/backend/private_media')
#
# Three things go wrong with that. The path of one developer's laptop gets
# committed to the repo. The path is wrong inside Docker and in production.
# And because the serialised path never matches the freshly-computed one on
# anyone else's machine, `makemigrations` detects a change every single time
# and generates an identical migration forever, which trains everyone to
# ignore migration drift -- at which point a real schema change slips
# through unnoticed.
#
# Django resolves a *callable* lazily at field-access time and serialises it
# as a plain reference (`users.storage.verification_document_storage`), so
# the migration carries no machine-specific state and each environment
# resolves PRIVATE_MEDIA_ROOT to its own correct path.


def _private_storage():
    """Local PRIVATE_MEDIA_ROOT, or — when S3 is configured — a private
    prefix in the bucket: objects without a public-read ACL, reachable only
    through short-lived signed URLs (or streamed by the app's own
    permission-checked views, which is how they're served today)."""
    if getattr(settings, "USE_S3", False):
        from storages.backends.s3 import S3Storage

        return S3Storage(location="private", default_acl="private", querystring_auth=True, querystring_expire=300)
    return FileSystemStorage(location=str(settings.PRIVATE_MEDIA_ROOT))


def verification_document_storage():
    return _private_storage()


def private_media_storage():
    """Same private location, for files that aren't identity documents
    (vet prescriptions, symptom photos, chat photos). A separate callable so
    each migration names what it means, not where it happens to live today."""
    return _private_storage()
