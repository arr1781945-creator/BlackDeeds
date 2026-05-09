"""
BlackDeeds Celery Beat Schedule
Periodic tasks for maintenance, health checks, compliance
"""
from celery.schedules import crontab

CELERYBEAT_SCHEDULE = {
    # Cleanup
    'cleanup-expired-tokens-hourly': {
        'task': 'apps.accounts.tasks.cleanup_expired_tokens_task',
        'schedule': crontab(minute=0),  # Every hour
    },
    'cleanup-jwt-blacklist-daily': {
        'task': 'apps.accounts.tasks.cleanup_expired_jwt_blacklist_task',
        'schedule': crontab(hour=2, minute=0),  # 2am daily
    },
    # Blockchain
    'check-blockchain-health-every-5min': {
        'task': 'apps.accounts.tasks.check_blockchain_network_health_task',
        'schedule': crontab(minute='*/5'),  # Every 5 minutes
    },
    # Compliance
    'check-expiring-certificates-daily': {
        'task': 'apps.accounts.tasks.check_expiring_certificates_task',
        'schedule': crontab(hour=8, minute=0),  # 8am daily
    },
    # Archive
    'archive-audit-logs-weekly': {
        'task': 'apps.accounts.tasks.archive_audit_logs_task',
        'schedule': crontab(hour=3, minute=0, day_of_week=0),  # Sunday 3am
        'kwargs': {'older_than_days': 30},
    },
    # PQC Key Rotation
    'pqc-key-rotation-monthly': {
        'task': 'apps.accounts.tasks.generate_periodic_pqc_key_rotation_task',
        'schedule': crontab(hour=1, minute=0, day_of_month=1),  # 1st of month 1am
    },
}
