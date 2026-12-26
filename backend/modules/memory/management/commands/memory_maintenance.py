from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Run memory maintenance: expire | consolidate | train_memo"

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["expire", "consolidate", "train_memo"])
        parser.add_argument("--tenant", default="default")

    def handle(self, *args, **o):
        from modules.gateway.catalog import effective_models_for_default_user
        from modules.memory import lifecycle
        from modules.memory.memo.trainer import train

        models = effective_models_for_default_user()
        if o["action"] == "expire":
            self.stdout.write(f"expired: {lifecycle.expire(o['tenant'])}")
        elif o["action"] == "consolidate":
            self.stdout.write(str(lifecycle.consolidate(o["tenant"], models)))
        else:
            self.stdout.write(str(train(o["tenant"], models)))
