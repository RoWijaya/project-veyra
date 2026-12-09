from django.core.management.base import BaseCommand

from core.account_mail_batch import deliver_account_mail_batch
from core.workers import run_worker


class Command(BaseCommand):
    help = "Deliver pending account verification mail with durable retries."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--interval", type=float, default=2)

    def handle(self, *args, **options):
        run_worker("account_mail", self.deliver_batch, once=options["once"], interval=max(0.2, options["interval"]))

    def deliver_batch(self, stopping):
        deliver_account_mail_batch(limit=100, per_queue_limit=50, stopping=stopping)
