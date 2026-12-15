from django.core.management.base import BaseCommand
from core.trades import maintain


class Command(BaseCommand):
    help = "Send meetup reminders, expire idle listings and renew enrollment checks."

    def handle(self, **options):
        maintain()
