import sys

from django.apps import AppConfig

# Management commands that should NOT eagerly load the (slow-to-load —
# see ready() below) classifier: migrations, test runs, shell sessions,
# etc. don't need it, and loading it during e.g. `manage.py test` would
# needlessly slow down every single test run's startup even though the
# actual test suite mocks/overrides the classifier per-test anyway.
_SKIP_PRELOAD_COMMANDS = {
    "migrate", "makemigrations", "test", "shell", "shell_plus", "collectstatic",
    "createsuperuser", "dbshell", "showmigrations", "check", "loaddata", "dumpdata",
}


class DiseaseDetectionConfig(AppConfig):
    name = 'disease_detection'

    def ready(self):
        # Loading the torch model (deserializing ~9MB of weights into a
        # live nn.Module) measured at up to ~40s in a resource-constrained
        # environment — see docs/DISEASE_MODEL_TRAINING.md. That's a
        # trivial one-time cost paid once per worker process at startup,
        # but a genuinely bad experience for whichever real user's request
        # happens to be the first one to hit a fresh worker and pay it
        # lazily instead. get_disease_classifier() caches its result
        # (module-level global), so this just moves the same unavoidable
        # cost earlier — nothing about correctness changes if this is
        # skipped or fails, since every call site already tolerates lazy
        # first-load latency and load failures (falls back to stub/legacy
        # per classifier.py's own fallback chain).
        command = sys.argv[1] if len(sys.argv) > 1 else None
        if command in _SKIP_PRELOAD_COMMANDS:
            return
        try:
            from .classifier import get_disease_classifier
            get_disease_classifier()
        except Exception:
            # Startup must never fail because the AI model didn't load —
            # same principle as everywhere else in this module. The
            # request-time fallback chain handles it from here.
            import logging
            logging.getLogger(__name__).exception(
                "Disease detection: classifier preload at startup failed — will retry lazily on first request"
            )
