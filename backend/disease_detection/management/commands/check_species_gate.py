"""
Measure the cattle-only species gate on YOUR OWN labelled photos.

The thresholds in disease_detection/species_gate.py were tuned on a small
set (37 images), so the accuracy numbers quoted there are optimistic. Run
this on a folder of real cattle photos and a folder of non-cattle photos
(goats, sheep, camels, buffalo-less scenes, people, random objects...) to
get an honest estimate — and to see exactly which photos it gets wrong.

Usage:
    python manage.py check_species_gate \\
        --cattle-dir /path/to/cattle_photos \\
        --other-dir  /path/to/goats_camels_people_etc

Either folder may be omitted (you'll just get half the report). Folders are
searched recursively for jpg/jpeg/png/jfif/webp/avif.

  cattle accepted   -> higher is better  (a miss = a real cow wrongly rejected)
  other  accepted   -> LOWER is better   (an accept = a goat/person "screened")
"""

import glob
import os
import time

from django.core.management.base import BaseCommand, CommandError

EXTENSIONS = ("jpg", "jpeg", "png", "jfif", "webp", "avif")


def find_images(directory):
    files = set()
    for ext in EXTENSIONS:
        for pattern in (f"*.{ext}", f"*.{ext.upper()}"):
            files.update(glob.glob(os.path.join(directory, "**", pattern), recursive=True))
    return sorted(files)


class Command(BaseCommand):
    help = "Evaluate the cattle-only species gate on labelled cattle / non-cattle photo folders."

    def add_arguments(self, parser):
        parser.add_argument("--cattle-dir", help="Folder of photos that ARE cattle (cow/bull/calf).")
        parser.add_argument("--other-dir", help="Folder of photos that are NOT cattle.")
        parser.add_argument("--verbose-all", action="store_true", help="Print every image, not just the mistakes.")

    def handle(self, *args, **options):
        from disease_detection.species_gate import get_species_gate

        if not options["cattle_dir"] and not options["other_dir"]:
            raise CommandError("Give at least one of --cattle-dir / --other-dir.")

        gate = get_species_gate()
        if gate is None:
            raise CommandError("Species gate failed to load — see the server log for the exception.")

        def run(directory, should_be_cattle):
            if not directory:
                return None
            if not os.path.isdir(directory):
                raise CommandError(f"Not a directory: {directory}")
            files = find_images(directory)
            wrong, errors, timings = [], [], []
            for path in files:
                try:
                    started = time.time()
                    result = gate.check(path)
                    timings.append(time.time() - started)
                except Exception as exc:  # unreadable file etc. — report, don't abort
                    errors.append((path, repr(exc)[:80]))
                    continue
                correct = result["is_cattle"] == should_be_cattle
                if options["verbose_all"] or not correct:
                    mark = "ok   " if correct else "WRONG"
                    self.stdout.write(
                        f"  {mark} {'cattle' if result['is_cattle'] else 'reject'} "
                        f"({result['reason']}, imagenet={result['imagenet_cattle']}, yolox={result['yolox_cow']}) "
                        f"{os.path.relpath(path, directory)}"
                    )
                if not correct:
                    wrong.append(path)
            evaluated = len(files) - len(errors)
            return {"total": len(files), "evaluated": evaluated, "wrong": len(wrong), "errors": errors, "timings": timings}

        self.stdout.write("")
        cattle = run(options["cattle_dir"], True)
        other = run(options["other_dir"], False)

        self.stdout.write("\n" + "=" * 60)
        if cattle:
            accepted = cattle["evaluated"] - cattle["wrong"]
            rate = 100 * accepted / max(1, cattle["evaluated"])
            self.stdout.write(f"CATTLE photos:     {accepted}/{cattle['evaluated']} accepted ({rate:.1f}%)  — misses are real cattle wrongly rejected")
        if other:
            accepted = other["wrong"]
            rate = 100 * accepted / max(1, other["evaluated"])
            self.stdout.write(f"NON-CATTLE photos: {accepted}/{other['evaluated']} wrongly accepted ({rate:.1f}%)  — lower is better")
        for label, section in (("cattle", cattle), ("other", other)):
            if section and section["errors"]:
                self.stdout.write(f"{len(section['errors'])} unreadable file(s) skipped in {label} folder, e.g. {section['errors'][0]}")
        timings = (cattle or {"timings": []})["timings"] + (other or {"timings": []})["timings"]
        if timings:
            self.stdout.write(f"Gate latency: mean {1000 * sum(timings) / len(timings):.0f} ms per photo")
