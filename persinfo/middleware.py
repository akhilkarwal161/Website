from django.conf import settings
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import render
from django_ratelimit.exceptions import Ratelimited

_CANONICAL_HOSTS = {'www.akhilkarwal.com': 'akhilkarwal.com'}


class WwwRedirectMiddleware:
    """
    301 redirects www.akhilkarwal.com to akhilkarwal.com (canonical non-www).
    Keeps path, query string, and fragment intact when DEBUG is False.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(':', 1)[0].lower()
        if not settings.DEBUG and host in _CANONICAL_HOSTS:
            redirect_url = f"{request.scheme}://{_CANONICAL_HOSTS[host]}{request.get_full_path()}"
            return HttpResponsePermanentRedirect(redirect_url)

        return self.get_response(request)


class RateLimitMiddleware:
    """Catches Ratelimited exceptions from django-ratelimit and returns a 429 page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, Ratelimited):
            return render(request, 'persinfo/429.html', status=429)
        return None

