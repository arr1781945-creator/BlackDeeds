"""
Audit Service - BlackDeeds Platform
"""
import hashlib
import json
import logging
from django.utils import timezone

logger = logging.getLogger('blackdeeds')


class AuditService:
    """Centralized audit logging service."""

    @staticmethod
    def log(
        user=None,
        action: str = 'read',
        resource_type: str = '',
        resource_id: str = '',
        resource_label: str = '',
        request=None,
        before_state: dict = None,
        after_state: dict = None,
        changes: dict = None,
        details: dict = None,
        is_sensitive: bool = False,
        is_success: bool = True,
        error_message: str = '',
        correlation_id: str = '',
        portal: str = '',
    ):
        """Create an audit log entry."""
        try:
            from .models import AuditLog
            ip = None
            ua = ''
            session_id = ''
            endpoint = ''
            http_method = ''
            response_status = None
            portal_detected = portal

            if request:
                x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
                ip = x_forwarded.split(',')[0].strip() if x_forwarded else request.META.get('REMOTE_ADDR')
                ua = request.META.get('HTTP_USER_AGENT', '')
                session_id = request.session.session_key or '' if hasattr(request, 'session') else ''
                endpoint = request.path
                http_method = request.method
                if not portal_detected and hasattr(request, 'user') and request.user.is_authenticated:
                    portal_detected = getattr(request.user, 'user_type', '')

            # Hash request body for sensitive operations
            request_body_hash = ''
            if is_sensitive and request and hasattr(request, 'body'):
                try:
                    request_body_hash = hashlib.sha256(request.body).hexdigest()
                except Exception:
                    pass

            AuditLog.objects.create(
                user=user,
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id),
                resource_label=resource_label,
                ip_address=ip,
                user_agent=ua,
                session_id=session_id,
                portal=portal_detected,
                endpoint=endpoint,
                http_method=http_method,
                request_body_hash=request_body_hash,
                before_state=before_state or {},
                after_state=after_state or {},
                changes=changes or {},
                is_sensitive=is_sensitive,
                is_success=is_success,
                error_message=error_message,
                correlation_id=correlation_id,
            )
        except Exception as e:
            logger.error(f"Audit log failed: {e}")

    @staticmethod
    def get_object_changes(before: dict, after: dict) -> dict:
        """Compute diff between before and after states."""
        changes = {}
        all_keys = set(list(before.keys()) + list(after.keys()))
        for key in all_keys:
            b = before.get(key)
            a = after.get(key)
            if b != a:
                changes[key] = {'before': b, 'after': a}
        return changes

    @staticmethod
    def model_to_dict(instance, exclude_fields=None) -> dict:
        """Serialize a model instance to dict for audit trail."""
        exclude = set(exclude_fields or ['password', 'private_key_encrypted', 'secret'])
        data = {}
        for field in instance._meta.get_fields():
            fname = getattr(field, 'name', None)
            if fname and fname not in exclude:
                try:
                    val = getattr(instance, fname)
                    if hasattr(val, '__iter__') and not isinstance(val, (str, bytes, dict, list)):
                        val = list(val.values_list('id', flat=True))
                    elif hasattr(val, 'isoformat'):
                        val = val.isoformat()
                    elif hasattr(val, '__str__') and not isinstance(val, (str, int, float, bool, type(None))):
                        val = str(val)
                    data[fname] = val
                except Exception:
                    pass
        return data
