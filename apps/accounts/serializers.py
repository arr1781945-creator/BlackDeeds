"""
Accounts Serializers - BlackDeeds Platform
"""
import hashlib
import secrets
from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from .models import (
    User, UserProfile, Role, UserRole, MFADevice, MFAChallenge,
    OAuthSession, SecurityEvent, KYCSubmission, PQCKeyPair, Notification
)


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=12)
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            'email', 'username', 'password', 'password_confirm',
            'user_type', 'first_name', 'last_name', 'phone_number',
            'national_id', 'organization_name', 'organization_type',
            'license_number', 'tax_id',
        ]

    def validate(self, data):
        if data['password'] != data.pop('password_confirm'):
            raise serializers.ValidationError({'password_confirm': 'Passwords do not match.'})
        return data

    def validate_user_type(self, value):
        allowed = ['notary', 'property_dev', 'land_owner', 'bank']
        if value not in allowed:
            raise serializers.ValidationError(f'user_type must be one of: {allowed}')
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value.lower()

    def validate_national_id(self, value):
        if value and len(value) != 16:
            raise serializers.ValidationError('NIK must be 16 digits.')
        return value

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.status = 'pending'
        user.password_changed_at = timezone.now()
        user.save()
        UserProfile.objects.create(user=user)
        return user


class UserLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    mfa_token = serializers.CharField(required=False, allow_blank=True)
    device_fingerprint = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        email = data.get('email', '').lower()
        password = data.get('password')
        request = self.context.get('request')
        user = authenticate(request=request, username=email, password=password)
        if not user:
            raise serializers.ValidationError({'non_field_errors': 'Invalid credentials.'})
        if user.status == 'locked':
            raise serializers.ValidationError({'non_field_errors': 'Account is locked. Contact support.'})
        if user.status == 'suspended':
            raise serializers.ValidationError({'non_field_errors': 'Account is suspended.'})
        if user.status == 'deactivated':
            raise serializers.ValidationError({'non_field_errors': 'Account has been deactivated.'})
        data['user'] = user
        return data

    def get_tokens(self, user):
        refresh = RefreshToken.for_user(user)
        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
        }


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = [
            'avatar_url', 'bio', 'address_line1', 'address_line2',
            'city', 'province', 'postal_code', 'country',
            'timezone', 'language', 'notification_preferences', 'ui_preferences',
        ]


class UserDetailSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer(read_only=True)
    roles = serializers.SerializerMethodField()
    full_name = serializers.ReadOnlyField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'username', 'user_type', 'status', 'full_name',
            'first_name', 'last_name', 'phone_number', 'national_id',
            'organization_name', 'organization_type', 'license_number', 'tax_id',
            'is_verified', 'is_mfa_enabled', 'mfa_required',
            'email_verified', 'phone_verified', 'kyc_verified', 'kyc_level',
            'pqc_public_key', 'pqc_signing_key',
            'created_at', 'updated_at', 'last_login', 'last_login_ip',
            'profile', 'roles',
        ]
        read_only_fields = [
            'id', 'status', 'is_verified', 'kyc_verified', 'kyc_level',
            'email_verified', 'created_at', 'updated_at', 'last_login',
        ]

    def get_roles(self, obj):
        return list(obj.roles.filter(is_active=True).values('name', 'display_name', 'portal'))


class MFADeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MFADevice
        fields = [
            'id', 'device_type', 'name', 'is_primary', 'is_confirmed',
            'is_active', 'last_used_at', 'use_count', 'created_at',
        ]
        read_only_fields = ['id', 'is_confirmed', 'last_used_at', 'use_count', 'created_at']


class MFAEnrollSerializer(serializers.Serializer):
    device_type = serializers.ChoiceField(choices=['totp', 'fido2', 'yubikey', 'sms', 'backup', 'dilithium'])
    device_name = serializers.CharField(max_length=100)
    phone_number = serializers.CharField(required=False)


class MFAVerifySerializer(serializers.Serializer):
    device_id = serializers.UUIDField()
    otp_code = serializers.CharField(required=False, max_length=8)
    fido2_response = serializers.JSONField(required=False)
    backup_code = serializers.CharField(required=False, max_length=50)


class KYCSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = KYCSubmission
        fields = [
            'id', 'submission_number', 'kyc_level', 'status',
            'id_type', 'id_number', 'id_expiry', 'id_country',
            'id_front_ipfs_hash', 'id_back_ipfs_hash', 'selfie_ipfs_hash',
            'liveness_score', 'face_match_score', 'address_verified',
            'risk_level', 'risk_score', 'pep_check', 'pep_match',
            'sanctions_check', 'sanctions_match',
            'reviewed_at', 'rejection_reason',
            'expires_at', 'created_at',
        ]
        read_only_fields = [
            'id', 'submission_number', 'status', 'liveness_score',
            'face_match_score', 'risk_level', 'risk_score',
            'pep_match', 'sanctions_match', 'reviewed_at',
            'rejection_reason', 'expires_at', 'created_at',
        ]

    def validate_kyc_level(self, value):
        user = self.context['request'].user
        if value < 1 or value > 3:
            raise serializers.ValidationError('KYC level must be 1, 2, or 3.')
        if user.kyc_level >= value:
            raise serializers.ValidationError('You already have this KYC level or higher.')
        return value


class PQCKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = PQCKeyPair
        fields = [
            'id', 'algorithm', 'purpose', 'public_key',
            'key_version', 'is_active', 'fingerprint',
            'activated_at', 'expires_at',
        ]
        read_only_fields = ['id', 'key_version', 'fingerprint', 'activated_at']


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=12)
    new_password_confirm = serializers.CharField(write_only=True)

    def validate(self, data):
        user = self.context['request'].user
        if not user.check_password(data['current_password']):
            raise serializers.ValidationError({'current_password': 'Current password is incorrect.'})
        if data['new_password'] != data['new_password_confirm']:
            raise serializers.ValidationError({'new_password_confirm': 'New passwords do not match.'})
        if data['current_password'] == data['new_password']:
            raise serializers.ValidationError({'new_password': 'New password must differ from current password.'})
        return data


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'title', 'body', 'channel', 'status', 'category', 'action_url', 'sent_at', 'read_at', 'created_at']
        read_only_fields = ['id', 'status', 'sent_at', 'created_at']


class SecurityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityEvent
        fields = [
            'id', 'event_type', 'severity', 'ip_address',
            'geolocation', 'details', 'risk_score',
            'is_resolved', 'created_at',
        ]
