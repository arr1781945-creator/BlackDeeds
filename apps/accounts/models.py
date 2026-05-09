"""
Accounts Models - BlackDeeds Platform
Covers: Users, RBAC, MFA Devices, OAuth Sessions, Security Events, KYC/AML
"""

import uuid
import secrets
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.utils import timezone
from django.contrib.postgres.fields import ArrayField


class TimeStampedModel(models.Model):
    """Abstract base with audit columns on every table."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.UUIDField(null=True, blank=True)
    updated_by = models.UUIDField(null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.UUIDField(null=True, blank=True)

    class Meta:
        abstract = True


# ─── RBAC ───────────────────────────────────────────────────────────────────

class Permission(TimeStampedModel):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    resource = models.CharField(max_length=100)
    action = models.CharField(max_length=50)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'rbac_permissions'
        indexes = [models.Index(fields=['resource', 'action']), models.Index(fields=['code'])]

    def __str__(self):
        return self.code


class Role(TimeStampedModel):
    PORTAL_CHOICES = [
        ('notary', 'Notaris/PPAT Portal'),
        ('property_dev', 'Developer Properti Portal'),
        ('land_owner', 'Individual/Pemilik Tanah Portal'),
        ('bank', 'Bank/Lembaga Keuangan Portal'),
        ('admin', 'System Administrator'),
        ('regulator', 'Regulator/BPN'),
    ]
    name = models.CharField(max_length=100, unique=True)
    display_name = models.CharField(max_length=200)
    portal = models.CharField(max_length=50, choices=PORTAL_CHOICES)
    description = models.TextField(blank=True)
    permissions = models.ManyToManyField(Permission, through='RolePermission', blank=True)
    is_system_role = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    level = models.PositiveIntegerField(default=0, help_text='Higher = more privileged')

    class Meta:
        db_table = 'rbac_roles'
        indexes = [models.Index(fields=['portal']), models.Index(fields=['is_active'])]

    def __str__(self):
        return self.display_name


class RolePermission(TimeStampedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='role_permissions')
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE)
    granted_by = models.UUIDField(null=True, blank=True)
    granted_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    conditions = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'rbac_role_permissions'
        unique_together = [('role', 'permission')]


# ─── USERS ──────────────────────────────────────────────────────────────────

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_verified', True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    USER_TYPE_CHOICES = [
        ('notary', 'Notaris/PPAT'),
        ('property_dev', 'Developer Properti'),
        ('land_owner', 'Pemilik Tanah'),
        ('bank', 'Bank/Lembaga Keuangan'),
        ('admin', 'Administrator'),
        ('regulator', 'Regulator/BPN'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending Verification'),
        ('active', 'Active'),
        ('suspended', 'Suspended'),
        ('deactivated', 'Deactivated'),
        ('locked', 'Locked'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, db_index=True)
    username = models.CharField(max_length=150, unique=True)
    user_type = models.CharField(max_length=20, choices=USER_TYPE_CHOICES, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)

    # Personal Info
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, blank=True)
    national_id = models.CharField(max_length=50, blank=True)  # NIK
    date_of_birth = models.DateField(null=True, blank=True)

    # Organization
    organization_name = models.CharField(max_length=255, blank=True)
    organization_type = models.CharField(max_length=100, blank=True)
    license_number = models.CharField(max_length=100, blank=True)  # Notary/developer license
    tax_id = models.CharField(max_length=50, blank=True)  # NPWP

    # Roles
    roles = models.ManyToManyField(Role, through='UserRole', blank=True)

    # Auth flags
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    is_mfa_enabled = models.BooleanField(default=False)
    mfa_required = models.BooleanField(default=True)
    email_verified = models.BooleanField(default=False)
    phone_verified = models.BooleanField(default=False)
    kyc_verified = models.BooleanField(default=False)
    kyc_level = models.PositiveIntegerField(default=0)

    # Security
    password_changed_at = models.DateTimeField(null=True, blank=True)
    failed_login_count = models.PositiveIntegerField(default=0)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    last_login_user_agent = models.TextField(blank=True)
    login_count = models.PositiveIntegerField(default=0)
    force_password_change = models.BooleanField(default=False)

    # PQC Public Keys
    pqc_public_key = models.TextField(blank=True, help_text='ML-KEM public key (base64)')
    pqc_signing_key = models.TextField(blank=True, help_text='ML-DSA public key (base64)')
    pqc_key_version = models.PositiveIntegerField(default=1)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'user_type']

    objects = UserManager()

    class Meta:
        db_table = 'users'
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['user_type', 'status']),
            models.Index(fields=['national_id']),
            models.Index(fields=['license_number']),
        ]

    def __str__(self):
        return f"{self.email} ({self.user_type})"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def has_permission(self, permission_code):
        return self.roles.filter(
            role_permissions__permission__code=permission_code,
            role_permissions__permission__is_active=True,
            is_active=True
        ).exists()


class UserRole(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_roles')
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    assigned_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='assigned_roles')
    assigned_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    reason = models.TextField(blank=True)

    class Meta:
        db_table = 'user_roles'
        unique_together = [('user', 'role')]
        indexes = [models.Index(fields=['user', 'is_active'])]


class UserProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    avatar_url = models.URLField(blank=True)
    bio = models.TextField(blank=True)
    address_line1 = models.CharField(max_length=255, blank=True)
    address_line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    province = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=10, blank=True)
    country = models.CharField(max_length=2, default='ID')
    timezone = models.CharField(max_length=50, default='Asia/Jakarta')
    language = models.CharField(max_length=10, default='id')
    notification_preferences = models.JSONField(default=dict)
    ui_preferences = models.JSONField(default=dict)

    class Meta:
        db_table = 'user_profiles'


# ─── MFA DEVICES ────────────────────────────────────────────────────────────

class MFADevice(TimeStampedModel):
    DEVICE_TYPE_CHOICES = [
        ('totp', 'TOTP (Authenticator App)'),
        ('fido2', 'FIDO2/WebAuthn (Hardware Key)'),
        ('yubikey', 'YubiKey'),
        ('sms', 'SMS OTP'),
        ('email', 'Email OTP'),
        ('backup', 'Backup Codes'),
        ('dilithium', 'Dilithium3 PQC Key'),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mfa_devices')
    device_type = models.CharField(max_length=20, choices=DEVICE_TYPE_CHOICES)
    name = models.CharField(max_length=100)
    is_primary = models.BooleanField(default=False)
    is_confirmed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    secret = models.TextField(blank=True, help_text='Encrypted secret/credential')
    credential_id = models.TextField(blank=True, unique=True, null=True)
    public_key = models.TextField(blank=True)
    aaguid = models.CharField(max_length=36, blank=True)
    sign_count = models.PositiveBigIntegerField(default=0)
    last_used_at = models.DateTimeField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)
    device_metadata = models.JSONField(default=dict)

    class Meta:
        db_table = 'mfa_devices'
        indexes = [
            models.Index(fields=['user', 'is_active']),
            models.Index(fields=['device_type']),
            models.Index(fields=['credential_id']),
        ]

    def __str__(self):
        return f"{self.user.email} - {self.device_type} - {self.name}"


class MFABackupCode(TimeStampedModel):
    device = models.ForeignKey(MFADevice, on_delete=models.CASCADE, related_name='backup_codes')
    code_hash = models.CharField(max_length=128)
    is_used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)
    used_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = 'mfa_backup_codes'


class MFAChallenge(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mfa_challenges')
    device = models.ForeignKey(MFADevice, on_delete=models.SET_NULL, null=True, blank=True)
    challenge_type = models.CharField(max_length=20)
    challenge_data = models.JSONField(default=dict)
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)

    class Meta:
        db_table = 'mfa_challenges'
        indexes = [models.Index(fields=['user', 'is_completed', 'expires_at'])]


# ─── OAUTH SESSIONS ──────────────────────────────────────────────────────────

class OAuthSession(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='oauth_sessions')
    session_key = models.CharField(max_length=255, unique=True, db_index=True)
    access_token_hash = models.CharField(max_length=255, db_index=True)
    refresh_token_hash = models.CharField(max_length=255, blank=True)
    client_id = models.CharField(max_length=255)
    scopes = ArrayField(models.CharField(max_length=100), default=list)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    device_fingerprint = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField()
    last_activity = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=255, blank=True)
    mfa_verified = models.BooleanField(default=False)
    mfa_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'oauth_sessions'
        indexes = [
            models.Index(fields=['user', 'is_active']),
            models.Index(fields=['session_key']),
            models.Index(fields=['expires_at']),
        ]


class JWTTokenBlacklist(TimeStampedModel):
    jti = models.CharField(max_length=255, unique=True, db_index=True)
    token_type = models.CharField(max_length=20, default='access')
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    expires_at = models.DateTimeField()
    revoked_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'jwt_token_blacklist'
        indexes = [models.Index(fields=['jti']), models.Index(fields=['expires_at'])]


# ─── SECURITY EVENTS ─────────────────────────────────────────────────────────

class SecurityEvent(TimeStampedModel):
    EVENT_TYPES = [
        ('login_success', 'Login Success'),
        ('login_failed', 'Login Failed'),
        ('logout', 'Logout'),
        ('password_changed', 'Password Changed'),
        ('mfa_enabled', 'MFA Enabled'),
        ('mfa_disabled', 'MFA Disabled'),
        ('mfa_success', 'MFA Success'),
        ('mfa_failed', 'MFA Failed'),
        ('token_revoked', 'Token Revoked'),
        ('account_locked', 'Account Locked'),
        ('account_unlocked', 'Account Unlocked'),
        ('suspicious_login', 'Suspicious Login'),
        ('ip_blocked', 'IP Blocked'),
        ('permission_denied', 'Permission Denied'),
        ('data_export', 'Data Export'),
        ('pqc_key_rotated', 'PQC Key Rotated'),
        ('fido2_registered', 'FIDO2 Device Registered'),
        ('fido2_removed', 'FIDO2 Device Removed'),
        ('brute_force_detected', 'Brute Force Detected'),
        ('session_hijack_detected', 'Session Hijack Detected'),
    ]
    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='security_events')
    event_type = models.CharField(max_length=50, choices=EVENT_TYPES, db_index=True)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='info', db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    user_agent = models.TextField(blank=True)
    geolocation = models.JSONField(default=dict)
    device_fingerprint = models.CharField(max_length=255, blank=True)
    session_id = models.CharField(max_length=255, blank=True)
    details = models.JSONField(default=dict)
    risk_score = models.FloatField(default=0.0)
    is_resolved = models.BooleanField(default=False)
    resolved_by = models.UUIDField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_notes = models.TextField(blank=True)

    class Meta:
        db_table = 'security_events'
        indexes = [
            models.Index(fields=['user', 'event_type']),
            models.Index(fields=['severity', 'is_resolved']),
            models.Index(fields=['created_at']),
            models.Index(fields=['ip_address']),
        ]


class IPBlocklist(TimeStampedModel):
    ip_address = models.GenericIPAddressField(unique=True, db_index=True)
    reason = models.CharField(max_length=255)
    block_type = models.CharField(max_length=20, choices=[('manual', 'Manual'), ('auto', 'Automatic'), ('threat_intel', 'Threat Intelligence')])
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    blocked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    threat_score = models.FloatField(default=0.0)
    country_code = models.CharField(max_length=2, blank=True)

    class Meta:
        db_table = 'ip_blocklist'


class TrustedDevice(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='trusted_devices')
    device_name = models.CharField(max_length=200)
    device_fingerprint = models.CharField(max_length=255, db_index=True)
    browser = models.CharField(max_length=100, blank=True)
    os = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    trusted_until = models.DateTimeField()
    last_seen = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'trusted_devices'
        indexes = [models.Index(fields=['user', 'device_fingerprint', 'is_active'])]


# ─── KYC / AML ──────────────────────────────────────────────────────────────

class KYCSubmission(TimeStampedModel):
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('under_review', 'Under Review'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('expired', 'Expired'),
    ]
    KYC_LEVEL_CHOICES = [(1, 'Basic'), (2, 'Standard'), (3, 'Enhanced')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='kyc_submissions')
    submission_number = models.CharField(max_length=50, unique=True, db_index=True)
    kyc_level = models.PositiveIntegerField(choices=KYC_LEVEL_CHOICES, default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', db_index=True)

    # ID Documents
    id_type = models.CharField(max_length=50, blank=True)
    id_number = models.CharField(max_length=100, blank=True)
    id_expiry = models.DateField(null=True, blank=True)
    id_country = models.CharField(max_length=2, default='ID')
    id_front_ipfs_hash = models.CharField(max_length=255, blank=True)
    id_back_ipfs_hash = models.CharField(max_length=255, blank=True)
    selfie_ipfs_hash = models.CharField(max_length=255, blank=True)
    liveness_score = models.FloatField(null=True, blank=True)

    # Biometric
    face_match_score = models.FloatField(null=True, blank=True)
    face_match_provider = models.CharField(max_length=100, blank=True)

    # Address Verification
    address_proof_ipfs_hash = models.CharField(max_length=255, blank=True)
    address_verified = models.BooleanField(default=False)

    # Risk
    risk_level = models.CharField(max_length=20, default='low', choices=[('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('very_high', 'Very High')])
    risk_score = models.FloatField(default=0.0)
    pep_check = models.BooleanField(default=False)
    pep_match = models.BooleanField(default=False)
    sanctions_check = models.BooleanField(default=False)
    sanctions_match = models.BooleanField(default=False)
    adverse_media_check = models.BooleanField(default=False)

    # Review
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_kyc')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    # Provider data
    provider_reference = models.CharField(max_length=255, blank=True)
    provider_data = models.JSONField(default=dict)

    class Meta:
        db_table = 'kyc_submissions'
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['kyc_level', 'status']),
            models.Index(fields=['submission_number']),
        ]


class AMLScreening(TimeStampedModel):
    SCREENING_TYPE = [
        ('sanctions', 'Sanctions Check'),
        ('pep', 'PEP Check'),
        ('adverse_media', 'Adverse Media'),
        ('transaction', 'Transaction Monitoring'),
        ('ongoing', 'Ongoing Monitoring'),
    ]
    RESULT_CHOICES = [
        ('clear', 'Clear'),
        ('hit', 'Hit'),
        ('potential_hit', 'Potential Hit'),
        ('false_positive', 'False Positive'),
        ('confirmed_match', 'Confirmed Match'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='aml_screenings')
    kyc_submission = models.ForeignKey(KYCSubmission, on_delete=models.SET_NULL, null=True, blank=True)
    screening_type = models.CharField(max_length=30, choices=SCREENING_TYPE)
    result = models.CharField(max_length=20, choices=RESULT_CHOICES, default='clear')
    match_score = models.FloatField(default=0.0)
    matched_name = models.CharField(max_length=255, blank=True)
    matched_entity = models.JSONField(default=dict)
    list_source = models.CharField(max_length=100, blank=True)
    is_reviewed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_aml')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    resolution = models.CharField(max_length=30, blank=True)
    resolution_notes = models.TextField(blank=True)
    raw_response = models.JSONField(default=dict)

    class Meta:
        db_table = 'aml_screenings'
        indexes = [
            models.Index(fields=['user', 'screening_type']),
            models.Index(fields=['result', 'is_reviewed']),
        ]


class SuspiciousActivityReport(TimeStampedModel):
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('filed', 'Filed'),
        ('acknowledged', 'Acknowledged'),
        ('investigating', 'Under Investigation'),
        ('closed', 'Closed'),
    ]

    report_number = models.CharField(max_length=50, unique=True, db_index=True)
    subject_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='sar_reports')
    reporter = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='filed_sar')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    activity_date = models.DateTimeField()
    activity_description = models.TextField()
    transaction_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    transaction_currency = models.CharField(max_length=3, default='IDR')
    suspicious_indicators = ArrayField(models.CharField(max_length=100), default=list)
    supporting_documents = models.JSONField(default=list)
    filed_at = models.DateTimeField(null=True, blank=True)
    regulatory_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'suspicious_activity_reports'


# ─── EMAIL VERIFICATION ─────────────────────────────────────────────────────

class EmailVerificationToken(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='email_tokens')
    token = models.CharField(max_length=255, unique=True, db_index=True, default=secrets.token_urlsafe)
    is_used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    purpose = models.CharField(max_length=50, default='email_verification')

    class Meta:
        db_table = 'email_verification_tokens'


class PasswordResetToken(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_reset_tokens')
    token_hash = models.CharField(max_length=255, unique=True, db_index=True)
    is_used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = 'password_reset_tokens'


# ─── PQC KEYS ────────────────────────────────────────────────────────────────

class PQCKeyPair(TimeStampedModel):
    ALGORITHM_CHOICES = [
        ('ML-KEM-512', 'ML-KEM-512 (Kyber-512)'),
        ('ML-KEM-768', 'ML-KEM-768 (Kyber-768)'),
        ('ML-KEM-1024', 'ML-KEM-1024 (Kyber-1024)'),
        ('ML-DSA-44', 'ML-DSA-44 (Dilithium2)'),
        ('ML-DSA-65', 'ML-DSA-65 (Dilithium3)'),
        ('ML-DSA-87', 'ML-DSA-87 (Dilithium5)'),
        ('SLH-DSA-SHA2-128s', 'SLH-DSA-SHA2-128s (SPHINCS+)'),
    ]
    PURPOSE_CHOICES = [
        ('encryption', 'Encryption'),
        ('signing', 'Digital Signing'),
        ('key_exchange', 'Key Exchange'),
        ('tls', 'TLS'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='pqc_key_pairs', null=True, blank=True)
    algorithm = models.CharField(max_length=30, choices=ALGORITHM_CHOICES)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    public_key = models.TextField()
    private_key_encrypted = models.TextField()
    key_version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    is_compromised = models.BooleanField(default=False)
    activated_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    rotated_at = models.DateTimeField(null=True, blank=True)
    fingerprint = models.CharField(max_length=128, db_index=True)

    class Meta:
        db_table = 'pqc_key_pairs'
        indexes = [
            models.Index(fields=['user', 'algorithm', 'is_active']),
            models.Index(fields=['fingerprint']),
        ]


class PQCSignature(TimeStampedModel):
    key_pair = models.ForeignKey(PQCKeyPair, on_delete=models.PROTECT)
    document_hash = models.CharField(max_length=255, db_index=True)
    signature = models.TextField()
    algorithm = models.CharField(max_length=30)
    signed_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, blank=True)
    is_valid = models.BooleanField(default=True)
    invalidated_at = models.DateTimeField(null=True, blank=True)
    invalidation_reason = models.CharField(max_length=255, blank=True)
    context = models.JSONField(default=dict, help_text='What was signed (certificate ID, transaction ID, etc.)')

    class Meta:
        db_table = 'pqc_signatures'
        indexes = [models.Index(fields=['document_hash']), models.Index(fields=['signed_by'])]


# ─── NOTIFICATIONS ───────────────────────────────────────────────────────────

class Notification(TimeStampedModel):
    CHANNEL_CHOICES = [('email', 'Email'), ('sms', 'SMS'), ('push', 'Push'), ('in_app', 'In-App'), ('webhook', 'Webhook')]
    STATUS_CHOICES = [('pending', 'Pending'), ('sent', 'Sent'), ('failed', 'Failed'), ('read', 'Read')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255)
    body = models.TextField()
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    category = models.CharField(max_length=50, blank=True)
    action_url = models.URLField(blank=True)
    metadata = models.JSONField(default=dict)
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    failed_reason = models.TextField(blank=True)
    retry_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'notifications'
        indexes = [models.Index(fields=['user', 'status', 'created_at'])]
