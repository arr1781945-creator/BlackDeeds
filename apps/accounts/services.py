"""
Accounts Services - BlackDeeds Platform
Cryptography, MFA, Security, PQC
"""

import hashlib
import hmac
import secrets
import base64
import logging
import pyotp
import struct
import time
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.core.mail import send_mail
from django.core.cache import cache
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.backends import default_backend

logger = logging.getLogger('blackdeeds')


class PQCCryptographyService:
    """
    Post-Quantum Cryptography service.
    Wraps ML-KEM (Kyber) and ML-DSA (Dilithium) operations.
    Falls back to classical crypto when PQC libraries aren't installed.
    """

    @staticmethod
    def generate_keypair(algorithm='ML-DSA-65'):
        """Generate a PQC key pair. Returns (public_key_b64, private_key_b64)."""
        try:
            # Try oqs (Open Quantum Safe) library first
            import oqs
            alg_map = {
                'ML-KEM-512': 'Kyber512',
                'ML-KEM-768': 'Kyber768',
                'ML-KEM-1024': 'Kyber1024',
                'ML-DSA-44': 'Dilithium2',
                'ML-DSA-65': 'Dilithium3',
                'ML-DSA-87': 'Dilithium5',
            }
            oqs_alg = alg_map.get(algorithm, 'Dilithium3')
            with oqs.Signature(oqs_alg) as sig:
                public_key = sig.generate_keypair()
                private_key = sig.export_secret_key()
            return (
                base64.b64encode(public_key).decode(),
                base64.b64encode(private_key).decode(),
            )
        except ImportError:
            logger.warning("oqs library not available, using classical RSA fallback")
            from cryptography.hazmat.primitives.asymmetric import rsa
            private_key = rsa.generate_private_key(public_exponent=65537, key_size=4096, backend=default_backend())
            pub_pem = private_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
            priv_pem = private_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
            return base64.b64encode(pub_pem).decode(), base64.b64encode(priv_pem).decode()

    @staticmethod
    def sign(private_key_b64: str, message: bytes, algorithm='ML-DSA-65') -> str:
        """Sign message with PQC private key. Returns base64 signature."""
        try:
            import oqs
            alg_map = {'ML-DSA-44': 'Dilithium2', 'ML-DSA-65': 'Dilithium3', 'ML-DSA-87': 'Dilithium5'}
            oqs_alg = alg_map.get(algorithm, 'Dilithium3')
            private_key = base64.b64decode(private_key_b64)
            with oqs.Signature(oqs_alg, private_key) as sig:
                signature = sig.sign(message)
            return base64.b64encode(signature).decode()
        except ImportError:
            from cryptography.hazmat.primitives.asymmetric import padding
            from cryptography.hazmat.primitives import hashes
            priv_pem = base64.b64decode(private_key_b64)
            private_key = serialization.load_pem_private_key(priv_pem, password=None, backend=default_backend())
            signature = private_key.sign(message, padding.PSS(mgf=padding.MGF1(hashes.SHA512()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA512())
            return base64.b64encode(signature).decode()

    @staticmethod
    def verify(public_key_b64: str, message: bytes, signature_b64: str, algorithm='ML-DSA-65') -> bool:
        """Verify PQC signature."""
        try:
            import oqs
            alg_map = {'ML-DSA-44': 'Dilithium2', 'ML-DSA-65': 'Dilithium3', 'ML-DSA-87': 'Dilithium5'}
            oqs_alg = alg_map.get(algorithm, 'Dilithium3')
            public_key = base64.b64decode(public_key_b64)
            signature = base64.b64decode(signature_b64)
            with oqs.Signature(oqs_alg) as sig:
                return sig.verify(message, signature, public_key)
        except ImportError:
            from cryptography.hazmat.primitives.asymmetric import padding
            from cryptography.hazmat.primitives import hashes
            try:
                pub_pem = base64.b64decode(public_key_b64)
                public_key = serialization.load_pem_public_key(pub_pem, backend=default_backend())
                signature = base64.b64decode(signature_b64)
                public_key.verify(signature, message, padding.PSS(mgf=padding.MGF1(hashes.SHA512()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA512())
                return True
            except Exception:
                return False

    @staticmethod
    def compute_fingerprint(public_key_b64: str) -> str:
        """SHA-256 fingerprint of public key."""
        data = base64.b64decode(public_key_b64)
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def encrypt_for_storage(data: bytes, key: str = None) -> tuple:
        """Encrypt data using AES-256-GCM. Returns (ciphertext_b64, nonce_b64)."""
        if key is None:
            key = settings.ENCRYPTION_KEY.encode()[:32].ljust(32, b'\0')
        else:
            key = key.encode()[:32].ljust(32, b'\0') if isinstance(key, str) else key[:32].ljust(32, b'\0')
        aesgcm = AESGCM(key)
        nonce = secrets.token_bytes(12)
        ciphertext = aesgcm.encrypt(nonce, data, None)
        return base64.b64encode(ciphertext).decode(), base64.b64encode(nonce).decode()

    @staticmethod
    def decrypt_from_storage(ciphertext_b64: str, nonce_b64: str, key: str = None) -> bytes:
        """Decrypt AES-256-GCM encrypted data."""
        if key is None:
            key = settings.ENCRYPTION_KEY.encode()[:32].ljust(32, b'\0')
        else:
            key = key.encode()[:32].ljust(32, b'\0') if isinstance(key, str) else key[:32].ljust(32, b'\0')
        aesgcm = AESGCM(key)
        ciphertext = base64.b64decode(ciphertext_b64)
        nonce = base64.b64decode(nonce_b64)
        return aesgcm.decrypt(nonce, ciphertext, None)

    @staticmethod
    def derive_document_key(master_key: str, document_id: str) -> bytes:
        """Derive per-document encryption key using HKDF."""
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=document_id.encode(),
            info=b'blackdeeds-document-key',
            backend=default_backend()
        )
        return hkdf.derive(master_key.encode() if isinstance(master_key, str) else master_key)


class MFAService:
    """Multi-Factor Authentication Service."""

    @staticmethod
    def generate_totp_secret() -> str:
        return pyotp.random_base32()

    @staticmethod
    def get_totp_uri(secret: str, email: str) -> str:
        totp = pyotp.TOTP(secret)
        return totp.provisioning_uri(name=email, issuer_name='BlackDeeds')

    @staticmethod
    def verify_totp(secret: str, code: str) -> bool:
        totp = pyotp.TOTP(secret)
        return totp.verify(code, valid_window=1)

    @staticmethod
    def generate_backup_codes(count: int = 10) -> list:
        return [secrets.token_hex(5).upper() for _ in range(count)]

    @staticmethod
    def hash_backup_code(code: str) -> str:
        return hashlib.sha256(code.upper().encode()).hexdigest()

    @staticmethod
    def verify_backup_code(code: str, stored_hash: str) -> bool:
        return hmac.compare_digest(
            MFAService.hash_backup_code(code),
            stored_hash
        )

    @staticmethod
    def generate_sms_otp() -> str:
        return ''.join([str(secrets.randbelow(10)) for _ in range(6)])

    @staticmethod
    def store_otp_in_cache(user_id: str, otp: str, ttl: int = 300) -> None:
        key = f'mfa_otp_{user_id}'
        cache.set(key, hashlib.sha256(otp.encode()).hexdigest(), ttl)

    @staticmethod
    def verify_cached_otp(user_id: str, otp: str) -> bool:
        key = f'mfa_otp_{user_id}'
        stored = cache.get(key)
        if not stored:
            return False
        is_valid = hmac.compare_digest(stored, hashlib.sha256(otp.encode()).hexdigest())
        if is_valid:
            cache.delete(key)
        return is_valid

    @staticmethod
    def begin_fido2_registration(user, rp_id: str, rp_name: str) -> dict:
        """Generate FIDO2 registration options."""
        try:
            from fido2.server import Fido2Server
            from fido2.webauthn import PublicKeyCredentialRpEntity, PublicKeyCredentialUserEntity
            rp = PublicKeyCredentialRpEntity(id=rp_id, name=rp_name)
            server = Fido2Server(rp)
            user_entity = PublicKeyCredentialUserEntity(
                id=str(user.id).encode(),
                name=user.email,
                display_name=user.full_name or user.email,
            )
            options, state = server.register_begin(user_entity, user_verification='required')
            # Cache state
            cache.set(f'fido2_reg_state_{user.id}', state, 300)
            return dict(options)
        except ImportError:
            logger.warning("fido2 library not available")
            # Return mock options for dev
            challenge = base64.b64encode(secrets.token_bytes(32)).decode()
            return {
                'challenge': challenge,
                'rp': {'id': rp_id, 'name': rp_name},
                'user': {'id': base64.b64encode(str(user.id).encode()).decode(), 'name': user.email, 'displayName': user.full_name},
                'pubKeyCredParams': [{'type': 'public-key', 'alg': -7}, {'type': 'public-key', 'alg': -257}],
                'timeout': 60000,
                'attestation': 'direct',
            }

    @staticmethod
    def complete_fido2_registration(user, credential_response: dict) -> dict:
        """Complete FIDO2 registration, return credential info."""
        try:
            from fido2.server import Fido2Server
            from fido2.webauthn import PublicKeyCredentialRpEntity
            rp = PublicKeyCredentialRpEntity(id=settings.FIDO2_RP_ID, name=settings.FIDO2_RP_NAME)
            server = Fido2Server(rp)
            state = cache.get(f'fido2_reg_state_{user.id}')
            if not state:
                raise ValueError('Registration state expired')
            from fido2.client import ClientData
            from fido2.cbor import decode as cbor_decode
            auth_data = server.register_complete(state, credential_response)
            cache.delete(f'fido2_reg_state_{user.id}')
            return {
                'credential_id': base64.b64encode(auth_data.credential_data.credential_id).decode(),
                'public_key': base64.b64encode(auth_data.credential_data.public_key).decode(),
                'aaguid': str(auth_data.credential_data.aaguid),
                'sign_count': auth_data.counter,
            }
        except (ImportError, Exception) as e:
            logger.error(f"FIDO2 registration error: {e}")
            raise ValueError(f"FIDO2 registration failed: {e}")


class SecurityService:
    """Security utilities: fingerprinting, risk scoring, event logging."""

    @staticmethod
    def compute_device_fingerprint(request) -> str:
        components = [
            request.META.get('HTTP_USER_AGENT', ''),
            request.META.get('HTTP_ACCEPT_LANGUAGE', ''),
            request.META.get('HTTP_ACCEPT_ENCODING', ''),
            request.META.get('HTTP_ACCEPT', ''),
        ]
        return hashlib.sha256('|'.join(components).encode()).hexdigest()

    @staticmethod
    def get_client_ip(request) -> str:
        x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded:
            return x_forwarded.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '')

    @staticmethod
    def calculate_login_risk_score(user, request, is_success: bool) -> float:
        score = 0.0
        ip = SecurityService.get_client_ip(request)
        fingerprint = SecurityService.compute_device_fingerprint(request)

        # New IP
        if user.last_login_ip and user.last_login_ip != ip:
            score += 20.0
        # New device
        if user.last_login_user_agent and user.last_login_user_agent != request.META.get('HTTP_USER_AGENT', ''):
            score += 15.0
        # Failed attempts
        score += min(user.failed_login_count * 10.0, 40.0)
        # Login failure itself
        if not is_success:
            score += 25.0
        # Suspicious user agent
        ua = request.META.get('HTTP_USER_AGENT', '').lower()
        if any(s in ua for s in ['sqlmap', 'nikto', 'nmap', 'masscan', 'burp']):
            score += 50.0
        return min(score, 100.0)

    @staticmethod
    def log_security_event(user, event_type: str, request=None, severity='info', details=None):
        from .models import SecurityEvent
        ip = SecurityService.get_client_ip(request) if request else None
        ua = request.META.get('HTTP_USER_AGENT', '') if request else ''
        SecurityEvent.objects.create(
            user=user,
            event_type=event_type,
            severity=severity,
            ip_address=ip,
            user_agent=ua,
            details=details or {},
            risk_score=SecurityService.calculate_login_risk_score(user, request, True) if request and user else 0.0,
        )

    @staticmethod
    def is_ip_blocked(ip: str) -> bool:
        from .models import IPBlocklist
        from django.utils import timezone
        return IPBlocklist.objects.filter(
            ip_address=ip,
            is_active=True
        ).filter(
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
        ).exists()

    @staticmethod
    def send_email_verification(user):
        from .models import EmailVerificationToken
        token = EmailVerificationToken.objects.create(
            user=user,
            token=secrets.token_urlsafe(48),
            expires_at=timezone.now() + timedelta(hours=24),
            purpose='email_verification',
        )
        verification_url = f"{settings.FIDO2_ORIGIN}/verify-email/{token.token}"
        send_mail(
            subject='BlackDeeds - Verify Your Email',
            message=f'Click to verify your email: {verification_url}',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=True,
        )
        return token

    @staticmethod
    def send_password_reset(user, request=None):
        from .models import PasswordResetToken
        raw_token = secrets.token_urlsafe(48)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        ip = SecurityService.get_client_ip(request) if request else None
        PasswordResetToken.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + timedelta(hours=1),
            ip_address=ip,
        )
        reset_url = f"{settings.FIDO2_ORIGIN}/reset-password/{raw_token}"
        send_mail(
            subject='BlackDeeds - Password Reset',
            message=f'Reset your password: {reset_url}\nThis link expires in 1 hour.',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=True,
        )


class KYCService:
    """KYC submission and risk scoring."""

    @staticmethod
    def generate_submission_number() -> str:
        ts = int(time.time() * 1000)
        rand = secrets.randbelow(9999)
        return f"KYC-{ts}-{rand:04d}"

    @staticmethod
    def calculate_risk_score(submission) -> tuple:
        """Returns (risk_score: float, risk_level: str)."""
        score = 0.0
        if submission.pep_match:
            score += 40.0
        if submission.sanctions_match:
            score += 50.0
        if submission.liveness_score and submission.liveness_score < 0.7:
            score += 20.0
        if submission.face_match_score and submission.face_match_score < 0.8:
            score += 15.0
        score = min(score, 100.0)
        if score >= 70:
            level = 'very_high'
        elif score >= 50:
            level = 'high'
        elif score >= 25:
            level = 'medium'
        else:
            level = 'low'
        return score, level

    @staticmethod
    def auto_approve_basic_kyc(submission) -> bool:
        """Auto-approve Level 1 KYC if all checks pass."""
        return (
            submission.kyc_level == 1
            and submission.liveness_score and submission.liveness_score >= 0.85
            and submission.face_match_score and submission.face_match_score >= 0.90
            and not submission.pep_match
            and not submission.sanctions_match
        )
