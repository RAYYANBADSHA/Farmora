import json
from pathlib import Path

from django.core.management.base import BaseCommand

from fraud_detection.ml import train

DEFAULT_CSV = Path(__file__).resolve().parent.parent.parent / "data" / "uci_shill_bidding_dataset.csv"


class Command(BaseCommand):
    help = (
        "Trains the AI Bid Fraud Detection model (scope 6.6) on the real "
        "UCI Shill Bidding Dataset (6,321 real eBay auction records, "
        "675 labeled shill-bidding cases) and reports genuine held-out "
        "precision/recall/F1, since this dataset — unlike pricing's — "
        "has real ground-truth labels."
    )

    def add_arguments(self, parser):
        parser.add_argument("--csv", type=str, default=str(DEFAULT_CSV))

    def handle(self, *args, **options):
        csv_path = Path(options["csv"])
        if not csv_path.exists():
            self.stderr.write(self.style.ERROR(f"CSV not found: {csv_path}"))
            return

        metrics = train(csv_path)

        self.stdout.write(self.style.SUCCESS(f"Trained fraud model: {metrics['model_version']}"))
        self.stdout.write(f"  Train/test split: {metrics['n_train']} / {metrics['n_test']}")
        self.stdout.write(f"  Held-out precision: {metrics['test_precision']}")
        self.stdout.write(f"  Held-out recall:    {metrics['test_recall']}")
        self.stdout.write(f"  Held-out F1:        {metrics['test_f1']}")
        self.stdout.write("")
        self.stdout.write(metrics["classification_report"])
