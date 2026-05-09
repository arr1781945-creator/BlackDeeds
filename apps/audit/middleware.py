"""Audit Middleware - auto-log all API requests"""
import time
import logging
from .services import AuditService

logger = logging.getLogger('blackdeeds')

AUDIT_SKIP_PATHS = ['/api/schema/', '/api/docs/', '/api/redoc/', '/static/', '/media/']
SENSITIVE_METHODS = ['POST', 'PUT', 'PATCH', 'DELETE']


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Skip non-API and documentation paths
        if any(request.path.startswith(p) for p in AUDIT_SKIP_PATHS):
            return self.get_response(request)

        start = time.time()
        response = self.get_response(request)
        duration_ms = int((time.time() - start) * 1000)

        # Only audit API calls with authenticated users
        if request.path.startswith('/api/') and hasattr(request, 'user') and request.user.is_authenticated:
            try:
                method = request.method
                action_map = {'GET': 'read', 'POST': 'create', 'PUT': 'update', 'PATCH': 'update', 'DELETE': 'delete'}
                action = action_map.get(method, 'read')

                # Extract resource type from URL segments
                parts = [p for p in request.path.strip('/').split('/') if p and p != 'api']
                resource_type = '/'.join(parts[:3]) if parts else 'api'

                AuditService.log(
                    user=request.user,
                    action=action,
                    resource_type=resource_type,
                    resource_id='',
                    request=request,
                    is_sensitive=method in SENSITIVE_METHODS,
                    is_success=response.status_code < 400,
                    error_message='' if response.status_code < 400 else f'HTTP {response.status_code}',
                )
            except Exception as e:
                logger.error(f"Audit middleware error: {e}")

        return response
