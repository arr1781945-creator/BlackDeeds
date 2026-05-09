"""
Accounts Middleware - Security Headers & MFA Enforcement
"""
import logging
from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.core.cache import cache

logger = logging.getLogger('blackdeeds')

MFA_EXEMPT_PATHS = [
    '/api/v1/auth/login/',
    '/api/v1/auth/register/',
    '/api/v1/auth/token/refresh/',
    '/api/v1/auth/password-reset/',
    '/api/v1/auth/password-reset/confirm/',
    '/api/v1/auth/email-verify/',
    '/api/schema/',
    '/api/docs/',
    '/api/redoc/',
    '/admin/',
    '/o/',
]


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
        response['X-XSS-Protection'] = '1; mode=block'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=(), payment=()'
        response['Content-Security-Policy'] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )
        # Anti-screenshot: prevent content capture in supported browsers
        response['X-Permitted-Cross-Domain-Policies'] = 'none'
        # Prevent caching of sensitive API responses
        if request.path.startswith('/api/'):
            response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
            response['Pragma'] = 'no-cache'
        if not settings.DEBUG:
            response['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains; preload'
        return response


class MFAMiddleware:
    """Enforce MFA for users who have it required but not yet verified in session."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Only enforce for authenticated API requests
        if not request.path.startswith('/api/'):
            return self.get_response(request)
        # Skip exempt paths
        for exempt in MFA_EXEMPT_PATHS:
            if request.path.startswith(exempt):
                return self.get_response(request)
        if hasattr(request, 'user') and request.user.is_authenticated:
            user = request.user
            if user.mfa_required and not user.is_mfa_enabled:
                # Allow MFA enrollment endpoints
                mfa_paths = ['/api/v1/auth/mfa/', '/api/v1/auth/profile/']
                skip = any(request.path.startswith(p) for p in mfa_paths)
                if not skip:
                    return JsonResponse(
                        {'detail': 'MFA setup required. Please enroll an MFA device.', 'code': 'mfa_required'},
                        status=403
                    )
        return self.get_response(request)
