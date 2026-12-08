from .models import Notification


def notify(user, kind, title, body="", url=""):
    """Create an in-app notification (shown on the Activity screen)."""
    return Notification.objects.create(user=user, kind=kind, title=title[:120], body=(body or "")[:255], url=url)
