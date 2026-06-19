from django.core.cache import cache
from rest_framework.throttling import BaseThrottle
from rest_framework.exceptions import Throttled
import time


class AutocompleteRateThrottle(BaseThrottle):
    """
    20 requests per minute per IP for the autocomplete endpoint.
    Implemented manually using Redis via django-redis cache.
    """
    RATE_LIMIT = 20
    WINDOW = 60  # seconds

    def get_cache_key(self, request):
        ip = self.get_ident(request)
        return f"throttle:autocomplete:{ip}"

    def allow_request(self, request, view):
        cache_key = self.get_cache_key(request)
        current_time = int(time.time())
        window_start = current_time - self.WINDOW

        # Get existing request timestamps
        history = cache.get(cache_key, [])

        # Filter to only requests within the current window
        history = [t for t in history if t > window_start]

        if len(history) >= self.RATE_LIMIT:
            self.wait_time = self.WINDOW - (current_time - history[0])
            return False

        # Add current request timestamp
        history.append(current_time)
        cache.set(cache_key, history, timeout=self.WINDOW)
        return True

    def wait(self):
        return getattr(self, "wait_time", self.WINDOW)