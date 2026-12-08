"""Online / offline status from the time each signed-in user was last active."""
from datetime import timedelta

from django.contrib.auth.signals import user_logged_out
from django.utils import timezone

from .models import User

# Open pages ping every 60s, so two minutes tolerates one missed ping.
ONLINE_WINDOW = timedelta(minutes=2)


class LastSeenMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            now = timezone.now()
            if not user.last_seen or now - user.last_seen > timedelta(seconds=30):
                User.objects.filter(pk=user.pk).update(last_seen=now)
                user.last_seen = now
        return self.get_response(request)


def go_offline(sender, request, user, **kwargs):
    """Logging out shows as offline straight away."""
    if user:
        User.objects.filter(pk=user.pk).update(last_seen=timezone.now() - ONLINE_WINDOW)


user_logged_out.connect(go_offline, dispatch_uid="swappi-go-offline")
