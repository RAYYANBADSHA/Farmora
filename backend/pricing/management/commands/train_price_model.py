from pathlib import Path

from django.core.management.base import BaseCommand

from pricing.data.generate_synthetic_dataset import generate_dataset
from pricing.ml import train


class Command(BaseCommand):
    help = (
        "Trains the AI Price Prediction model (scope 6.4). By default, "
        "generates the documented synthetic dataset first (see "
        "pricing/data/generate_synthetic_dataset.py for why, and how to "
        "swap in the real CID/Mandi data once it's downloadable in your "
        "environment). Pass --csv to train on your own file instead."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv", type=str, default=None,
            help="Path to a training CSV (columns: animal_type, age_months, "
                 "weight_kg, purpose, location, month, price). Omit to "
                 "auto-generate the synthetic dataset.",
        )
        parser.add_argument("--rows", type=int, default=4000, help="Rows to generate (ignored if --csv is given).")

    def handle(self, *args, **options):
        csv_path = options["csv"]

        if not csv_path:
            self.stdout.write("No --csv given — generating the documented synthetic dataset...")
            csv_path = generate_dataset(n_rows=options["rows"])
            self.stdout.write(self.style.WARNING(
                f"Trained on SYNTHETIC data ({csv_path}) — see the module docstring in "
                "generate_synthetic_dataset.py before using this in production. "
                "Swap in real Mandi/CID price data and retrain when available."
            ))
        else:
            csv_path = Path(csv_path)
            if not csv_path.exists():
                self.stderr.write(self.style.ERROR(f"CSV not found: {csv_path}"))
                return

        out_path = train(csv_path)
        self.stdout.write(self.style.SUCCESS(f"Trained price model saved to {out_path}"))
