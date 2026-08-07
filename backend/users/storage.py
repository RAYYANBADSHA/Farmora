from django.conf import settings
from django.core.files.storage import FileSystemStorage

# A completely separate storage location from the public MEDIA_ROOT.
# Nothing in urls.py ever exposes PRIVATE_MEDIA_ROOT directly — files here
# are only reachable through an authenticated, ownership-checked view.
verification_document_storage = FileSystemStorage(location=str(settings.PRIVATE_MEDIA_ROOT))
