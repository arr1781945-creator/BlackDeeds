"""
Fraud Detection Service, Views, URLs - BlackDeeds Platform
"""
import logging
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.blockchain.models import FraudAlert, FraudRule, FraudCase

logger = logging.getLogger('blackdeeds')


# ─── SERVICE ──────────────────────────────────────────────────────────────────

class FraudDetectionService:
    """Real-time fraud detection and scoring."""

    @staticmethod
    def check_login(user, ip: str) -> dict:
        """Check login event for fraud indicators."""
        score = 0.0
        indicators = []

        # Velocity: too many logins in short window
        from django.core.cache import cache
        login_key = f'logins_{user.id}_1h'
        login_count = cache.get(login_key, 0)
        cache.set(login_key, login_count + 1, 3600)
        if login_count > 10:
            score += 40.0
            indicators.append('high_login_velocity')

        # IP velocity
        ip_key = f'ip_logins_{ip}_1h'
        ip_count = cache.get(ip_key, 0)
        cache.set(ip_key, ip_count + 1, 3600)
        if ip_count > 20:
            score += 30.0
            indicators.append('ip_velocity')

        if score >= 50:
            FraudDetectionService._create_alert(
                user=user, rule_name='login_velocity',
                severity='high' if score >= 70 else 'medium',
                score=score, evidence={'indicators': indicators, 'ip': ip}
            )
        return {'score': score, 'indicators': indicators}

    @staticmethod
    def check_transfer(transfer) -> dict:
        """Check ownership transfer for fraud indicators."""
        score = 0.0
        indicators = []

        # Large value transfers
        if transfer.transaction_amount and float(transfer.transaction_amount) > 5_000_000_000:
            score += 25.0
            indicators.append('high_value_transfer')

        # New owner account check
        owner = transfer.new_owner
        if (timezone.now() - owner.created_at).days < 30:
            score += 20.0
            indicators.append('new_account_receiver')

        # KYC check
        if not owner.kyc_verified:
            score += 30.0
            indicators.append('unverified_kyc_receiver')

        # Multiple transfers on same day
        from apps.certificates.models import OwnershipTransfer
        same_day_count = OwnershipTransfer.objects.filter(
            certificate=transfer.certificate,
            created_at__date=timezone.now().date()
        ).count()
        if same_day_count > 1:
            score += 35.0
            indicators.append('multiple_same_day_transfers')

        if score >= 50:
            FraudDetectionService._create_alert(
                user=transfer.previous_owner,
                rule_name='suspicious_transfer',
                severity='critical' if score >= 80 else 'high',
                score=score,
                evidence={'indicators': indicators, 'transfer_id': str(transfer.id)},
                related_transaction_id=transfer.id,
            )
        return {'score': score, 'indicators': indicators}

    @staticmethod
    def _create_alert(user, rule_name: str, severity: str, score: float, evidence: dict, related_transaction_id=None):
        """Create a fraud alert."""
        try:
            rule, _ = FraudRule.objects.get_or_create(
                name=rule_name,
                defaults={
                    'rule_type': 'velocity',
                    'description': f'Auto-generated rule: {rule_name}',
                    'threshold_score': 50.0,
                }
            )
            import secrets
            alert_number = f"FRAUD-{int(timezone.now().timestamp())}-{secrets.token_hex(4).upper()}"
            FraudAlert.objects.create(
                alert_number=alert_number,
                rule=rule,
                subject_user=user,
                status='open',
                severity=severity,
                fraud_score=score,
                evidence=evidence,
                related_transaction_id=related_transaction_id,
            )
        except Exception as e:
            logger.error(f"Fraud alert creation failed: {e}")


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class FraudRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = FraudRule
        fields = ['id', 'name', 'rule_type', 'description', 'threshold_score', 'is_active', 'triggers_alert', 'triggers_block', 'version']


class FraudAlertSerializer(serializers.ModelSerializer):
    subject_email = serializers.SerializerMethodField()

    class Meta:
        model = FraudAlert
        fields = [
            'id', 'alert_number', 'rule', 'subject_user', 'subject_email',
            'status', 'severity', 'fraud_score', 'evidence',
            'related_transaction_id', 'related_certificate_id',
            'assigned_to', 'investigated_at', 'resolved_at',
            'resolution_notes', 'actions_taken', 'sar_filed', 'sar_reference',
            'created_at',
        ]

    def get_subject_email(self, obj):
        return obj.subject_user.email if obj.subject_user_id else None


class FraudCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = FraudCase
        fields = [
            'id', 'case_number', 'alerts', 'status', 'description',
            'estimated_loss', 'assigned_investigator',
            'opened_at', 'closed_at', 'police_report_number',
            'evidence_ipfs_cids', 'resolution',
        ]


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class FraudRuleListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FraudRuleSerializer

    def get_queryset(self):
        if self.request.user.user_type not in ('admin',):
            return FraudRule.objects.none()
        return FraudRule.objects.all()


class FraudAlertListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FraudAlertSerializer

    def get_queryset(self):
        user = self.request.user
        if user.user_type not in ('admin',):
            return FraudAlert.objects.none()
        qs = FraudAlert.objects.select_related('rule', 'subject_user').order_by('-created_at')
        severity = self.request.query_params.get('severity')
        status_filter = self.request.query_params.get('status')
        if severity:
            qs = qs.filter(severity=severity)
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs


class FraudAlertResolveView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, alert_id):
        if request.user.user_type not in ('admin',):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            alert = FraudAlert.objects.get(id=alert_id)
        except FraudAlert.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        new_status = request.data.get('status', 'false_positive')
        alert.status = new_status
        alert.resolved_at = timezone.now()
        alert.resolution_notes = request.data.get('notes', '')
        alert.save(update_fields=['status', 'resolved_at', 'resolution_notes'])
        return Response(FraudAlertSerializer(alert).data)


class FraudCheckTransferView(APIView):
    """Manually trigger fraud check on a transfer."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, transfer_id):
        from apps.certificates.models import OwnershipTransfer
        if request.user.user_type not in ('admin', 'compliance'):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            transfer = OwnershipTransfer.objects.get(id=transfer_id)
        except OwnershipTransfer.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        result = FraudDetectionService.check_transfer(transfer)
        return Response(result)


class FraudCaseListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FraudCaseSerializer

    def get_queryset(self):
        if self.request.user.user_type != 'admin':
            return FraudCase.objects.none()
        return FraudCase.objects.prefetch_related('alerts').order_by('-opened_at')


app_name = 'fraud'

urlpatterns = [
    path('rules/', FraudRuleListView.as_view(), name='rule_list'),
    path('alerts/', FraudAlertListView.as_view(), name='alert_list'),
    path('alerts/<uuid:alert_id>/resolve/', FraudAlertResolveView.as_view(), name='alert_resolve'),
    path('check-transfer/<uuid:transfer_id>/', FraudCheckTransferView.as_view(), name='check_transfer'),
    path('cases/', FraudCaseListView.as_view(), name='case_list'),
]
