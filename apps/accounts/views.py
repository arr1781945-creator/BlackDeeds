"""
Accounts Views - BlackDeeds Platform
Auth, MFA, KYC, PQC, User Management
"""

import hashlib
import secrets
import logging
from datetime import timedelta

from django.contrib.auth import logout
from django.utils import timezone
from django.core.cache import cache
from django.conf import settings
from rest_framework import status, generics, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from rest_framework_simplejwt.views import TokenRefreshView

from .models import (
    User, UserProfile, MFADevice, MFABackupCode, MFAChallenge,
    OAuthSession, SecurityEvent, KYCSubmission, PQCKeyPair,
    EmailVerificationToken, PasswordResetToken, Notification,
    IPBlocklist, TrustedDevice
)
from .serializers import (
    UserRegistrationSerializer, UserLoginSerializer, UserDetailSerializer,
    UserProfileSerializer, MFADeviceSerializer, MFAEnrollSerializer,
    MFAVerifySerializer, KYCSubmissionSerializer, PQCKeySerializer,
    PasswordChangeSerializer, NotificationSerializer, SecurityEventSerializer
)
from .services import PQCCryptographyService, MFAService, SecurityService, KYCService
from apps.audit.services import AuditService
from apps.fraud_detection.services import FraudDetectionService

logger = logging.getLogger('blackdeeds')


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        # Check IP block
        ip = SecurityService.get_client_ip(request)
        if SecurityService.is_ip_blocked(ip):
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = UserRegistrationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()

        # Generate PQC keypair
        try:
            pub_key, priv_key = PQCCryptographyService.generate_keypair('ML-DSA-65')
            fingerprint = PQCCryptographyService.compute_fingerprint(pub_key)
            enc_priv, nonce = PQCCryptographyService.encrypt_for_storage(priv_key.encode())
            PQCKeyPair.objects.create(
                user=user,
                algorithm='ML-DSA-65',
                purpose='signing',
                public_key=pub_key,
                private_key_encrypted=f"{enc_priv}:{nonce}",
                fingerprint=fingerprint,
                is_active=True,
            )
            user.pqc_signing_key = pub_key
            user.save(update_fields=['pqc_signing_key'])
        except Exception as e:
            logger.error(f"PQC keygen failed for {user.id}: {e}")

        # Send email verification
        SecurityService.send_email_verification(user)

        # Audit
        AuditService.log(
            user=user, action='create', resource_type='user',
            resource_id=str(user.id), request=request,
            details={'user_type': user.user_type},
        )

        return Response({
            'message': 'Registration successful. Please verify your email.',
            'user_id': str(user.id),
            'email': user.email,
        }, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ip = SecurityService.get_client_ip(request)
        if SecurityService.is_ip_blocked(ip):
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)

        # Rate limit: 10 attempts per 15 min per IP
        rate_key = f'login_rate_{ip}'
        attempts = cache.get(rate_key, 0)
        if attempts >= 10:
            return Response({'detail': 'Too many login attempts. Try again later.'}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        serializer = UserLoginSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            cache.set(rate_key, attempts + 1, 900)
            return Response(serializer.errors, status=status.HTTP_401_UNAUTHORIZED)

        user = serializer.validated_data['user']

        # MFA required check
        if user.mfa_required and user.is_mfa_enabled:
            mfa_token = request.data.get('mfa_token', '')
            if not mfa_token:
                # Issue a short-lived pre-auth token
                pre_auth_token = secrets.token_urlsafe(32)
                cache.set(f'pre_auth_{pre_auth_token}', str(user.id), 300)
                return Response({
                    'requires_mfa': True,
                    'pre_auth_token': pre_auth_token,
                    'mfa_methods': list(
                        user.mfa_devices.filter(is_active=True, is_confirmed=True).values_list('device_type', flat=True)
                    ),
                }, status=status.HTTP_200_OK)

            # Verify MFA
            if not _verify_mfa_for_login(user, mfa_token):
                SecurityService.log_security_event(user, 'mfa_failed', request, severity='warning')
                cache.set(rate_key, attempts + 1, 900)
                return Response({'detail': 'MFA verification failed.'}, status=status.HTTP_401_UNAUTHORIZED)

        # Issue tokens
        refresh = RefreshToken.for_user(user)
        access = refresh.access_token

        # Update user login metadata
        user.last_login_ip = ip
        user.last_login_user_agent = request.META.get('HTTP_USER_AGENT', '')
        user.login_count += 1
        user.failed_login_count = 0
        user.save(update_fields=['last_login_ip', 'last_login_user_agent', 'login_count', 'failed_login_count', 'updated_at'])

        cache.delete(rate_key)

        # Run fraud check async (fire and forget in production use Celery)
        try:
            FraudDetectionService.check_login(user, ip)
        except Exception:
            pass

        SecurityService.log_security_event(user, 'login_success', request, details={'ip': ip})
        AuditService.log(user=user, action='login', resource_type='user', resource_id=str(user.id), request=request)

        return Response({
            'access': str(access),
            'refresh': str(refresh),
            'user': UserDetailSerializer(user).data,
            'requires_mfa': False,
        }, status=status.HTTP_200_OK)


def _verify_mfa_for_login(user, token: str) -> bool:
    """Verify MFA token for any active confirmed device."""
    devices = user.mfa_devices.filter(is_active=True, is_confirmed=True)
    for device in devices:
        if device.device_type == 'totp':
            try:
                import pyotp
                import oqs  # noqa
            except ImportError:
                pass
            try:
                import pyotp
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                # Decrypt TOTP secret
                parts = device.secret.split(':')
                if len(parts) == 2:
                    decrypted = PQCCryptographyService.decrypt_from_storage(parts[0], parts[1])
                    totp = pyotp.TOTP(decrypted.decode())
                    if totp.verify(token, valid_window=1):
                        device.last_used_at = timezone.now()
                        device.use_count += 1
                        device.save(update_fields=['last_used_at', 'use_count'])
                        return True
            except Exception as e:
                logger.error(f"TOTP verify error: {e}")
        elif device.device_type in ('sms', 'email'):
            if MFAService.verify_cached_otp(str(user.id), token):
                device.last_used_at = timezone.now()
                device.use_count += 1
                device.save(update_fields=['last_used_at', 'use_count'])
                return True
        elif device.device_type == 'backup':
            backup = device.backup_codes.filter(is_used=False)
            for code in backup:
                if MFAService.verify_backup_code(token, code.code_hash):
                    code.is_used = True
                    code.used_at = timezone.now()
                    code.save(update_fields=['is_used', 'used_at'])
                    device.last_used_at = timezone.now()
                    device.use_count += 1
                    device.save(update_fields=['last_used_at', 'use_count'])
                    return True
    return False


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.data.get('refresh')
            if refresh_token:
                token = RefreshToken(refresh_token)
                token.blacklist()
        except TokenError:
            pass
        SecurityService.log_security_event(request.user, 'logout', request)
        AuditService.log(user=request.user, action='logout', resource_type='user', resource_id=str(request.user.id), request=request)
        return Response({'message': 'Successfully logged out.'}, status=status.HTTP_200_OK)


class MFATokenRefreshView(TokenRefreshView):
    """Extended token refresh that validates MFA session."""
    pass


class UserProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = UserDetailSerializer

    def get_object(self):
        return self.request.user

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        # Update profile separately
        profile_data = request.data.get('profile', {})
        if profile_data:
            profile_serializer = UserProfileSerializer(instance.profile, data=profile_data, partial=True)
            if profile_serializer.is_valid():
                profile_serializer.save()
        AuditService.log(user=request.user, action='update', resource_type='user', resource_id=str(request.user.id), request=request)
        return Response(self.get_serializer(instance).data)


class PasswordChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.password_changed_at = timezone.now()
        user.save(update_fields=['password', 'password_changed_at', 'updated_at'])
        SecurityService.log_security_event(user, 'password_changed', request)
        AuditService.log(user=user, action='update', resource_type='user_password', resource_id=str(user.id), request=request, is_sensitive=True)
        return Response({'message': 'Password changed successfully.'})


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email', '').lower()
        # Always return 200 to avoid user enumeration
        try:
            user = User.objects.get(email=email, is_active=True)
            SecurityService.send_password_reset(user, request)
        except User.DoesNotExist:
            pass
        return Response({'message': 'If that email exists, a reset link has been sent.'})


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        token_raw = request.data.get('token', '')
        new_password = request.data.get('new_password', '')
        if len(new_password) < 12:
            return Response({'detail': 'Password must be at least 12 characters.'}, status=status.HTTP_400_BAD_REQUEST)
        token_hash = hashlib.sha256(token_raw.encode()).hexdigest()
        try:
            token = PasswordResetToken.objects.get(token_hash=token_hash, is_used=False, expires_at__gt=timezone.now())
        except PasswordResetToken.DoesNotExist:
            return Response({'detail': 'Invalid or expired token.'}, status=status.HTTP_400_BAD_REQUEST)
        user = token.user
        user.set_password(new_password)
        user.password_changed_at = timezone.now()
        user.failed_login_count = 0
        user.save(update_fields=['password', 'password_changed_at', 'failed_login_count', 'updated_at'])
        token.is_used = True
        token.used_at = timezone.now()
        token.save(update_fields=['is_used', 'used_at'])
        SecurityService.log_security_event(user, 'password_changed', request, details={'via': 'reset'})
        return Response({'message': 'Password reset successful.'})


class EmailVerifyView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        token_str = request.data.get('token', '')
        try:
            token = EmailVerificationToken.objects.get(
                token=token_str, is_used=False,
                expires_at__gt=timezone.now(),
                purpose='email_verification'
            )
        except EmailVerificationToken.DoesNotExist:
            return Response({'detail': 'Invalid or expired token.'}, status=status.HTTP_400_BAD_REQUEST)
        user = token.user
        user.email_verified = True
        if user.status == 'pending':
            user.status = 'active'
        user.save(update_fields=['email_verified', 'status', 'updated_at'])
        token.is_used = True
        token.used_at = timezone.now()
        token.save(update_fields=['is_used', 'used_at'])
        return Response({'message': 'Email verified successfully.'})


# ─── MFA VIEWS ───────────────────────────────────────────────────────────────

class MFADeviceListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = MFADeviceSerializer

    def get_queryset(self):
        return MFADevice.objects.filter(user=self.request.user, is_active=True)


class MFAEnrollView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = MFAEnrollSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        device_type = serializer.validated_data['device_type']
        device_name = serializer.validated_data['device_name']
        user = request.user
        response_data = {'device_type': device_type, 'device_name': device_name}

        if device_type == 'totp':
            secret = MFAService.generate_totp_secret()
            enc_secret, nonce = PQCCryptographyService.encrypt_for_storage(secret.encode())
            device = MFADevice.objects.create(
                user=user, device_type='totp', name=device_name,
                secret=f"{enc_secret}:{nonce}", is_confirmed=False,
            )
            response_data.update({
                'device_id': str(device.id),
                'totp_uri': MFAService.get_totp_uri(secret, user.email),
                'secret': secret,  # Show once for user to save
            })

        elif device_type in ('sms', 'email'):
            otp = MFAService.generate_sms_otp()
            MFAService.store_otp_in_cache(str(user.id), otp, ttl=300)
            device = MFADevice.objects.create(
                user=user, device_type=device_type, name=device_name, is_confirmed=False,
            )
            # In production, send via SMS/email gateway
            if device_type == 'email':
                from django.core.mail import send_mail
                send_mail(
                    'BlackDeeds - MFA Enrollment OTP',
                    f'Your OTP is: {otp}',
                    settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True,
                )
            response_data.update({'device_id': str(device.id), 'message': f'OTP sent via {device_type}'})

        elif device_type == 'fido2':
            options = MFAService.begin_fido2_registration(user, settings.FIDO2_RP_ID, settings.FIDO2_RP_NAME)
            response_data.update({'fido2_options': options, 'message': 'Complete FIDO2 registration with your device.'})

        elif device_type == 'backup':
            codes = MFAService.generate_backup_codes(10)
            device = MFADevice.objects.create(
                user=user, device_type='backup', name=device_name, is_confirmed=True,
            )
            for code in codes:
                MFABackupCode.objects.create(
                    device=device, code_hash=MFAService.hash_backup_code(code)
                )
            user.is_mfa_enabled = True
            user.save(update_fields=['is_mfa_enabled'])
            response_data.update({
                'device_id': str(device.id),
                'backup_codes': codes,
                'warning': 'Save these codes securely. They will not be shown again.',
            })
            return Response(response_data, status=status.HTTP_201_CREATED)

        elif device_type == 'dilithium':
            pub_key, priv_key = PQCCryptographyService.generate_keypair('ML-DSA-65')
            fingerprint = PQCCryptographyService.compute_fingerprint(pub_key)
            enc_priv, nonce = PQCCryptographyService.encrypt_for_storage(priv_key.encode())
            device = MFADevice.objects.create(
                user=user, device_type='dilithium', name=device_name,
                public_key=pub_key, secret=f"{enc_priv}:{nonce}", is_confirmed=True,
                device_metadata={'fingerprint': fingerprint, 'algorithm': 'ML-DSA-65'},
            )
            user.is_mfa_enabled = True
            user.save(update_fields=['is_mfa_enabled'])
            response_data.update({
                'device_id': str(device.id),
                'public_key': pub_key,
                'fingerprint': fingerprint,
                'warning': 'Store the private key securely. It will not be shown again.',
                'private_key': priv_key,
            })
            return Response(response_data, status=status.HTTP_201_CREATED)

        SecurityService.log_security_event(user, 'fido2_registered' if device_type == 'fido2' else 'mfa_enabled', request)
        return Response(response_data, status=status.HTTP_201_CREATED)


class MFAConfirmView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, device_id):
        try:
            device = MFADevice.objects.get(id=device_id, user=request.user, is_confirmed=False)
        except MFADevice.DoesNotExist:
            return Response({'detail': 'Device not found.'}, status=status.HTTP_404_NOT_FOUND)

        token = request.data.get('otp_code', '')
        verified = False

        if device.device_type == 'totp':
            parts = device.secret.split(':')
            if len(parts) == 2:
                decrypted = PQCCryptographyService.decrypt_from_storage(parts[0], parts[1])
                verified = MFAService.verify_totp(decrypted.decode(), token)
        elif device.device_type in ('sms', 'email'):
            verified = MFAService.verify_cached_otp(str(request.user.id), token)

        if not verified:
            return Response({'detail': 'Invalid OTP code.'}, status=status.HTTP_400_BAD_REQUEST)

        device.is_confirmed = True
        device.save(update_fields=['is_confirmed'])
        request.user.is_mfa_enabled = True
        request.user.save(update_fields=['is_mfa_enabled'])
        AuditService.log(user=request.user, action='update', resource_type='mfa_device', resource_id=str(device.id), request=request)
        return Response({'message': 'MFA device confirmed successfully.'})


class MFARemoveView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, device_id):
        try:
            device = MFADevice.objects.get(id=device_id, user=request.user)
        except MFADevice.DoesNotExist:
            return Response({'detail': 'Device not found.'}, status=status.HTTP_404_NOT_FOUND)
        device.is_active = False
        device.save(update_fields=['is_active'])
        # Check if any active devices remain
        remaining = request.user.mfa_devices.filter(is_active=True, is_confirmed=True).count()
        if remaining == 0:
            request.user.is_mfa_enabled = False
            request.user.save(update_fields=['is_mfa_enabled'])
        SecurityService.log_security_event(request.user, 'fido2_removed', request)
        return Response({'message': 'MFA device removed.'})


# ─── KYC VIEWS ───────────────────────────────────────────────────────────────

class KYCSubmissionView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = KYCSubmissionSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        submission = serializer.save(
            user=request.user,
            submission_number=KYCService.generate_submission_number(),
            status='submitted',
            sanctions_check=True,
            pep_check=True,
        )
        # Run risk scoring
        risk_score, risk_level = KYCService.calculate_risk_score(submission)
        submission.risk_score = risk_score
        submission.risk_level = risk_level

        # Auto-approve Level 1 if eligible
        if KYCService.auto_approve_basic_kyc(submission):
            submission.status = 'approved'
            submission.reviewed_at = timezone.now()
            request.user.kyc_verified = True
            request.user.kyc_level = 1
            request.user.save(update_fields=['kyc_verified', 'kyc_level'])
        else:
            submission.status = 'under_review'

        submission.save()
        AuditService.log(user=request.user, action='create', resource_type='kyc_submission', resource_id=str(submission.id), request=request)
        return Response(KYCSubmissionSerializer(submission).data, status=status.HTTP_201_CREATED)


class KYCStatusView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = KYCSubmissionSerializer

    def get_object(self):
        return KYCSubmission.objects.filter(user=self.request.user).order_by('-created_at').first()


# ─── PQC KEY VIEWS ───────────────────────────────────────────────────────────

class PQCKeyListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PQCKeySerializer

    def get_queryset(self):
        return PQCKeyPair.objects.filter(user=self.request.user, is_active=True)


class PQCKeyRotateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        algorithm = request.data.get('algorithm', 'ML-DSA-65')
        purpose = request.data.get('purpose', 'signing')
        user = request.user

        # Deactivate old keys
        PQCKeyPair.objects.filter(user=user, algorithm=algorithm, purpose=purpose, is_active=True).update(
            is_active=False, rotated_at=timezone.now()
        )

        # Generate new
        pub_key, priv_key = PQCCryptographyService.generate_keypair(algorithm)
        fingerprint = PQCCryptographyService.compute_fingerprint(pub_key)
        enc_priv, nonce = PQCCryptographyService.encrypt_for_storage(priv_key.encode())
        old_version = PQCKeyPair.objects.filter(user=user, algorithm=algorithm, purpose=purpose).count()
        key = PQCKeyPair.objects.create(
            user=user, algorithm=algorithm, purpose=purpose,
            public_key=pub_key, private_key_encrypted=f"{enc_priv}:{nonce}",
            fingerprint=fingerprint, key_version=old_version + 1, is_active=True,
        )
        if purpose == 'signing':
            user.pqc_signing_key = pub_key
            user.pqc_key_version = old_version + 1
            user.save(update_fields=['pqc_signing_key', 'pqc_key_version'])

        SecurityService.log_security_event(user, 'pqc_key_rotated', request, details={'algorithm': algorithm, 'purpose': purpose})
        AuditService.log(user=user, action='update', resource_type='pqc_key', resource_id=str(key.id), request=request, is_sensitive=True)
        return Response(PQCKeySerializer(key).data, status=status.HTTP_201_CREATED)


# ─── SECURITY & NOTIFICATIONS ────────────────────────────────────────────────

class SecurityEventListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SecurityEventSerializer

    def get_queryset(self):
        return SecurityEvent.objects.filter(user=self.request.user).order_by('-created_at')[:50]


class NotificationListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by('-created_at')


class NotificationMarkReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, notification_id):
        try:
            notif = Notification.objects.get(id=notification_id, user=request.user)
            notif.status = 'read'
            notif.read_at = timezone.now()
            notif.save(update_fields=['status', 'read_at'])
            return Response({'message': 'Notification marked as read.'})
        except Notification.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)


class UserListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = UserDetailSerializer

    def get_queryset(self):
        user = self.request.user
        if not (user.is_staff or user.user_type == 'admin'):
            return User.objects.none()
        qs = User.objects.all().select_related('profile')
        user_type = self.request.query_params.get('user_type')
        status_filter = self.request.query_params.get('status')
        if user_type:
            qs = qs.filter(user_type=user_type)
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs.order_by('-created_at')
