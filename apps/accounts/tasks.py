"""
BlackDeeds Celery Tasks
Async blockchain minting, IPFS operations, notifications, compliance checks
"""
import logging
from celery import shared_task
from django.utils import timezone

logger = logging.getLogger('blackdeeds')


# ─── BLOCKCHAIN TASKS ────────────────────────────────────────────────────────

@shared_task(bind=True, max_retries=5, default_retry_delay=60)
def mint_certificate_nft_task(self, certificate_id: str):
    """Async NFT minting for a land certificate."""
    try:
        from apps.certificates.models import LandCertificate
        from apps.blockchain.services import BlockchainService
        cert = LandCertificate.objects.get(id=certificate_id)
        if cert.nft_token_id:
            logger.info(f"Certificate {certificate_id} already minted: {cert.nft_token_id}")
            return {'status': 'already_minted', 'token_id': cert.nft_token_id}
        result = BlockchainService.mint_certificate_nft(cert)
        cert.nft_token_id = result['token_id']
        cert.blockchain_tx_hash = result['tx_hash']
        cert.blockchain_network = result['network']
        cert.blockchain_minted_at = timezone.now()
        cert.save(update_fields=['nft_token_id', 'blockchain_tx_hash', 'blockchain_network', 'blockchain_minted_at'])
        logger.info(f"Certificate {certificate_id} minted: token {result['token_id']}")
        return result
    except Exception as exc:
        logger.error(f"Mint task failed for {certificate_id}: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def transfer_nft_task(self, transfer_id: str):
    """Async NFT transfer on chain."""
    try:
        from apps.certificates.models import OwnershipTransfer
        from apps.blockchain.services import BlockchainService
        transfer = OwnershipTransfer.objects.get(id=transfer_id)
        BlockchainService.transfer_nft_async(transfer)
        return {'status': 'transferred', 'transfer_id': transfer_id}
    except Exception as exc:
        logger.error(f"NFT transfer task failed for {transfer_id}: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def confirm_blockchain_transaction_task(self, tx_record_id: str):
    """Poll blockchain until transaction is confirmed."""
    try:
        from apps.blockchain.models import BlockchainTransaction
        from apps.blockchain.services import BlockchainService
        tx = BlockchainTransaction.objects.get(id=tx_record_id)
        if tx.status == 'confirmed':
            return {'status': 'already_confirmed'}
        confirmed = BlockchainService.verify_transaction(tx.network.name, tx.tx_hash)
        if confirmed:
            tx.status = 'confirmed'
            tx.confirmed_at = timezone.now()
            tx.confirmations = tx.network.confirmations_required
            tx.save(update_fields=['status', 'confirmed_at', 'confirmations'])
            logger.info(f"TX {tx.tx_hash} confirmed")
            return {'status': 'confirmed', 'tx_hash': tx.tx_hash}
        else:
            raise self.retry(exc=Exception(f"TX {tx.tx_hash} not yet confirmed"))
    except Exception as exc:
        raise self.retry(exc=exc)


# ─── IPFS TASKS ──────────────────────────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def pin_ipfs_content_task(self, cid: str, record_id: str = None):
    """Pin IPFS content to ensure availability."""
    try:
        from apps.ipfs_storage.services import IPFSService
        pinned = IPFSService.pin(cid)
        if record_id:
            from apps.blockchain.models import IPFSRecord
            IPFSRecord.objects.filter(id=record_id).update(
                status='pinned', pin_count=1
            )
        logger.info(f"IPFS pin {'succeeded' if pinned else 'failed'} for {cid}")
        return {'cid': cid, 'pinned': pinned}
    except Exception as exc:
        logger.error(f"IPFS pin task failed for {cid}: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=2, default_retry_delay=300)
def archive_audit_logs_task(self, older_than_days: int = 30):
    """Archive audit logs older than X days to IPFS."""
    try:
        import json
        from datetime import timedelta
        from apps.blockchain.models import AuditLog, AuditLogArchive
        from apps.ipfs_storage.services import IPFSService
        cutoff = timezone.now() - timedelta(days=older_than_days)
        logs = AuditLog.objects.filter(created_at__lt=cutoff, ipfs_archived=False)[:1000]
        if not logs.exists():
            return {'status': 'nothing_to_archive'}

        period_start = logs.order_by('created_at').first().created_at
        period_end = logs.order_by('-created_at').first().created_at

        log_data = [
            {
                'id': str(l.id), 'user': str(l.user_id), 'action': l.action,
                'resource_type': l.resource_type, 'resource_id': l.resource_id,
                'ip_address': l.ip_address, 'created_at': l.created_at.isoformat(),
                'is_success': l.is_success,
            }
            for l in logs
        ]
        archive_bytes = json.dumps(log_data).encode()
        cid = IPFSService.upload(archive_bytes, file_name=f'audit_archive_{period_start.date()}.json')

        import hashlib
        sha256 = hashlib.sha256(archive_bytes).hexdigest()
        AuditLogArchive.objects.create(
            period_start=period_start, period_end=period_end,
            record_count=len(log_data), ipfs_cid=cid, sha256_hash=sha256,
        )
        logs.update(ipfs_archived=True, ipfs_archive_cid=cid)
        logger.info(f"Archived {len(log_data)} audit logs to IPFS: {cid}")
        return {'status': 'archived', 'count': len(log_data), 'cid': cid}
    except Exception as exc:
        logger.error(f"Audit archive task failed: {exc}")
        raise self.retry(exc=exc)


# ─── NOTIFICATION TASKS ──────────────────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_notification_task(self, notification_id: str):
    """Send a pending notification via configured channel."""
    try:
        from apps.accounts.models import Notification
        from django.core.mail import send_mail
        from django.conf import settings
        notif = Notification.objects.get(id=notification_id, status='pending')

        if notif.channel == 'email':
            send_mail(
                subject=notif.title,
                message=notif.body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[notif.user.email],
                fail_silently=False,
            )
        elif notif.channel == 'sms':
            # In production: integrate with Twilio, Nexmo, etc.
            logger.info(f"SMS notification (stub) to {notif.user.phone_number}: {notif.body[:50]}")
        elif notif.channel == 'in_app':
            pass  # Already saved to DB, frontend polls

        notif.status = 'sent'
        notif.sent_at = timezone.now()
        notif.save(update_fields=['status', 'sent_at'])
        return {'status': 'sent', 'notification_id': notification_id}
    except Exception as exc:
        logger.error(f"Notification task failed {notification_id}: {exc}")
        try:
            from apps.accounts.models import Notification
            Notification.objects.filter(id=notification_id).update(
                retry_count=__import__('django.db.models', fromlist=['F']).F('retry_count') + 1,
                failed_reason=str(exc),
            )
        except Exception:
            pass
        raise self.retry(exc=exc)


@shared_task
def send_transfer_notifications_task(transfer_id: str):
    """Notify all parties when a transfer status changes."""
    try:
        from apps.certificates.models import OwnershipTransfer
        from apps.accounts.models import Notification
        transfer = OwnershipTransfer.objects.select_related(
            'previous_owner', 'new_owner', 'certificate'
        ).get(id=transfer_id)
        cert_num = transfer.certificate.certificate_number

        notifications = [
            Notification(
                user=transfer.previous_owner,
                title=f'Transfer Update: {cert_num}',
                body=f'Your land certificate transfer ({transfer.transfer_reference}) status: {transfer.status}.',
                channel='email',
                category='transfer',
                action_url=f'/transfers/{transfer.id}/',
            ),
            Notification(
                user=transfer.new_owner,
                title=f'Incoming Transfer: {cert_num}',
                body=f'Land certificate transfer to you ({transfer.transfer_reference}) status: {transfer.status}.',
                channel='email',
                category='transfer',
                action_url=f'/transfers/{transfer.id}/',
            ),
        ]
        Notification.objects.bulk_create(notifications)
        for n in Notification.objects.filter(user__in=[transfer.previous_owner, transfer.new_owner], status='pending').order_by('-created_at')[:2]:
            send_notification_task.delay(str(n.id))
    except Exception as e:
        logger.error(f"Transfer notification failed for {transfer_id}: {e}")


# ─── COMPLIANCE TASKS ────────────────────────────────────────────────────────

@shared_task
def run_compliance_checks_task(transfer_id: str):
    """Run full compliance check suite for a transfer asynchronously."""
    try:
        from apps.certificates.models import OwnershipTransfer
        from apps.compliance.views import ComplianceService
        transfer = OwnershipTransfer.objects.get(id=transfer_id)
        checks = ComplianceService.run_checks_for_transfer(transfer)
        blocking = [c for c in checks if c.status == 'failed' and c.rule.is_blocking]
        if blocking:
            transfer.status = 'documents_required'
            transfer.notes = f"Blocked by compliance: {', '.join(c.rule.code for c in blocking)}"
            transfer.save(update_fields=['status', 'notes'])
        logger.info(f"Compliance checks done for transfer {transfer_id}: {len(checks)} rules, {len(blocking)} blocking")
        return {'transfer_id': transfer_id, 'checks': len(checks), 'blocking': len(blocking)}
    except Exception as e:
        logger.error(f"Compliance task failed for {transfer_id}: {e}")


@shared_task
def run_aml_screening_task(user_id: str):
    """Run AML/sanctions screening for a user."""
    try:
        from apps.accounts.models import User
        from apps.compliance.views import ComplianceService
        user = User.objects.get(id=user_id)
        result = ComplianceService.screen_for_sanctions(user)
        logger.info(f"AML screening done for {user.email}: {result.get('overall')}")
        return result
    except Exception as e:
        logger.error(f"AML screening task failed for {user_id}: {e}")


# ─── FRAUD TASKS ─────────────────────────────────────────────────────────────

@shared_task
def check_transfer_fraud_task(transfer_id: str):
    """Run fraud detection on a transfer."""
    try:
        from apps.certificates.models import OwnershipTransfer
        from apps.fraud_detection.services import FraudDetectionService
        transfer = OwnershipTransfer.objects.get(id=transfer_id)
        result = FraudDetectionService.check_transfer(transfer)
        return result
    except Exception as e:
        logger.error(f"Fraud check task failed for {transfer_id}: {e}")


# ─── MAINTENANCE TASKS ───────────────────────────────────────────────────────

@shared_task
def cleanup_expired_tokens_task():
    """Clean up expired MFA challenges, email tokens, password reset tokens."""
    try:
        from apps.accounts.models import MFAChallenge, EmailVerificationToken, PasswordResetToken
        mfa_deleted = MFAChallenge.objects.filter(expires_at__lt=timezone.now()).delete()[0]
        email_deleted = EmailVerificationToken.objects.filter(expires_at__lt=timezone.now(), is_used=False).delete()[0]
        pwd_deleted = PasswordResetToken.objects.filter(expires_at__lt=timezone.now(), is_used=False).delete()[0]
        logger.info(f"Cleanup: {mfa_deleted} MFA, {email_deleted} email, {pwd_deleted} pwd tokens")
        return {'mfa': mfa_deleted, 'email': email_deleted, 'password_reset': pwd_deleted}
    except Exception as e:
        logger.error(f"Token cleanup failed: {e}")


@shared_task
def cleanup_expired_jwt_blacklist_task():
    """Remove expired JWT blacklist entries."""
    try:
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
        expired = OutstandingToken.objects.filter(expires_at__lt=timezone.now())
        count = expired.count()
        BlacklistedToken.objects.filter(token__in=expired).delete()
        expired.delete()
        logger.info(f"JWT blacklist cleanup: {count} expired tokens removed")
        return {'removed': count}
    except Exception as e:
        logger.error(f"JWT cleanup failed: {e}")


@shared_task
def check_blockchain_network_health_task():
    """Periodic blockchain node health check."""
    try:
        from apps.blockchain.models import BlockchainNetwork
        from apps.blockchain.services import BlockchainService
        networks = BlockchainNetwork.objects.filter(is_active=True)
        results = {}
        for network in networks:
            health = BlockchainService.get_network_status(network.name)
            network.health_status = 'healthy' if health.get('connected') else 'down'
            network.last_checked_at = timezone.now()
            network.save(update_fields=['health_status', 'last_checked_at'])
            results[network.name] = health.get('connected', False)
        return results
    except Exception as e:
        logger.error(f"Network health check failed: {e}")


@shared_task
def check_expiring_certificates_task():
    """Notify owners of certificates expiring within 90 days."""
    try:
        from datetime import timedelta
        from apps.certificates.models import LandCertificate
        from apps.accounts.models import Notification
        upcoming = timezone.now().date() + timedelta(days=90)
        expiring = LandCertificate.objects.filter(
            expiry_date__lte=upcoming,
            expiry_date__gte=timezone.now().date(),
            status='active',
        ).select_related('current_owner')
        notifications = []
        for cert in expiring:
            if cert.current_owner:
                days_left = (cert.expiry_date - timezone.now().date()).days
                notifications.append(Notification(
                    user=cert.current_owner,
                    title=f'Certificate Expiring: {cert.certificate_number}',
                    body=f'Your land certificate {cert.certificate_number} expires in {days_left} days. Please renew.',
                    channel='email',
                    category='expiry_warning',
                ))
        if notifications:
            Notification.objects.bulk_create(notifications)
        return {'expiring_count': len(notifications)}
    except Exception as e:
        logger.error(f"Expiry check task failed: {e}")


@shared_task
def generate_periodic_pqc_key_rotation_task():
    """Auto-rotate PQC keys older than 1 year."""
    try:
        from datetime import timedelta
        from apps.accounts.models import PQCKeyPair, User
        from apps.accounts.services import PQCCryptographyService
        cutoff = timezone.now() - timedelta(days=365)
        old_keys = PQCKeyPair.objects.filter(activated_at__lt=cutoff, is_active=True)
        rotated = 0
        for key in old_keys[:50]:  # Batch 50 at a time
            old_keys.filter(id=key.id).update(is_active=False, rotated_at=timezone.now())
            try:
                pub, priv = PQCCryptographyService.generate_keypair(key.algorithm)
                fp = PQCCryptographyService.compute_fingerprint(pub)
                enc, nonce = PQCCryptographyService.encrypt_for_storage(priv.encode())
                PQCKeyPair.objects.create(
                    user=key.user, algorithm=key.algorithm, purpose=key.purpose,
                    public_key=pub, private_key_encrypted=f"{enc}:{nonce}",
                    fingerprint=fp, key_version=key.key_version + 1, is_active=True,
                )
                rotated += 1
            except Exception as e:
                logger.error(f"PQC rotation failed for key {key.id}: {e}")
        logger.info(f"PQC key rotation: {rotated} keys rotated")
        return {'rotated': rotated}
    except Exception as e:
        logger.error(f"PQC rotation task failed: {e}")
