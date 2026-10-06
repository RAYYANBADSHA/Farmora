"""
Single source of truth for which species the trained disease model
actually covers. Used by BOTH the automatic listing screening
(listings/health_screening.py) and the standalone Health Center check
(this app's own views.py/serializers.py) — previously these had two
separate, inconsistent implementations of this same guard, and the
standalone check's copy didn't exist at all, which is exactly how a goat
photo got a confident "Healthy" verdict from a cattle-only model in
production. One definition now; both call sites import it.
"""

from listings.models import Listing

# Cattle only — see model_data/torch_v1/training_report.json's dataset
# provenance. Buffalo is visually and clinically closer to cattle than
# goat/sheep/camel are, but no buffalo-specific validation exists in the
# training data. Extending this list should only happen alongside actual
# validated accuracy numbers for that species, not before.
SCREENABLE_ANIMAL_TYPES = {Listing.AnimalType.COW}
