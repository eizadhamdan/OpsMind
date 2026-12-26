from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Train the conventional-classifier judgment baselines (approach D) on the train split."

    def add_arguments(self, parser):
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.judgments.datasets import train_classifiers

        for k, v in train_classifiers(o["tenant"]).items():
            self.stdout.write(f"{k}: {v}")
