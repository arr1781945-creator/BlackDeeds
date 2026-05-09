"""
Compliance Service, Views, URLs - BlackDeeds Platform
KYC/AML enforcement, regulatory reporting, compliance checks
"""
import logging
import secrets
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from apps.blockchain.models import ComplianceRule, ComplianceCheck, RegulatoryReport
from apps.accounts.models import AMLScreening, SuspiciousActivityReport, KYCSubmission
from apps.audit.services import AuditService

logger = logging.getLogger('blackdeeds')


# ─── SERVICE ──────────────────────────────────────────────────────────────────

class ComplianceService:
    @staticmethod
    def run_checks_for_transfer(transfer) -> list:
        """Run all compliance rules for a transfer."""
        results = []
        rules = ComplianceRule.objects.filter(is_active=True, category__in=['aml', 'kyc', 'transaction_limit', 'land_law'])
        for rule in rules:
            result = ComplianceService._evaluate_rule(rule, transfer)
            check = ComplianceCheck.objects.create(
                rule=rule,
                subject_user=transfer.previous_owner,
                subject_object_type='ownership_transfer',
                subject_object_id=transfer.id,
                status=result['status'],
                score=result.get('score', 0),
                details=result,
                findings=result.get('findings', []),
                is_automated=True,
                checked_at=timezone.now(),
            )
            results.append(check)
        return results

    @staticmethod
    def _evaluate_rule(rule: ComplianceRule, transfer) -> dict:
        """Evaluate a single compliance rule."""
        params = rule.parameters
        findings = []
        if rule.category == 'transaction_limit':
            limit = params.get('max_amount', 10_000_000_000)
            amount = float(transfer.transaction_amount or 0)
            if amount > limit:
                findings.append(f'Transaction amount {amount:,.0f} exceeds limit {limit:,.0f}')
                return {'status': 'failed', 'score': 100, 'findings': findings}
        elif rule.category == 'kyc':
            if not transfer.new_owner.kyc_verified:
                findings.append('New owner KYC not verified')
                return {'status': 'failed', 'score': 80, 'findings': findings}
            if transfer.new_owner.kyc_level < params.get('min_kyc_level', 1):
                findings.append(f"KYC level {transfer.new_owner.kyc_level} below required {params.get('min_kyc_level', 1)}")
                return {'status': 'failed', 'score': 60, 'findings': findings}
        elif rule.category == 'foreign_ownership':
            if hasattr(transfer.new_owner, 'profile') and transfer.new_owner.profile.country != 'ID':
                findings.append('Foreign ownership restriction applies')
                return {'status': 'warning', 'score': 50, 'findings': findings}
        return {'status': 'passed', 'score': 0, 'findings': []}

    @staticmethod
    def generate_report_number(report_type: str) -> str:
        ts = int(timezone.now().timestamp())
        rand = secrets.token_hex(4).upper()
        return f"{report_type}-{ts}-{rand}"

    @staticmethod
    def screen_for_sanctions(user) -> dict:
        """AML sanctions screening (stub - integrates with PPATK/OJK in production)."""
        result = {
            'sanctions_match': False,
            'pep_match': False,
            'adverse_media': False,
            'overall': 'clear',
            'provider': 'internal_stub',
        }
        # In production: call Refinitiv World-Check, Dow Jones, PPATK API
        AMLScreening.objects.create(
            user=user,
            screening_type='sanctions',
            result='clear',
            match_score=0.0,
            list_source='PPATK/OJK stub',
            raw_response=result,
        )
        return result


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class ComplianceRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplianceRule
        fields = ['id', 'code', 'name', 'category', 'severity', 'description', 'is_active', 'is_blocking', 'regulatory_reference', 'effective_date', 'expiry_date', 'created_at']


class ComplianceCheckSerializer(serializers.ModelSerializer):
    rule_name = serializers.SerializerMethodField()
    rule_code = serializers.SerializerMethodField()

    class Meta:
        model = ComplianceCheck
        fields = [
            'id', 'rule', 'rule_name', 'rule_code',
            'subject_user', 'subject_object_type', 'subject_object_id',
            'status', 'score', 'details', 'findings',
            'is_automated', 'checked_at', 'checked_by',
            'waived_by', 'waiver_reason', 'waiver_expires_at',
            'remediation_required', 'remediation_deadline', 'created_at',
        ]

    def get_rule_name(self, obj):
        return obj.rule.name if obj.rule_id else None

    def get_rule_code(self, obj):
        return obj.rule.code if obj.rule_id else None


class RegulatoryReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegulatoryReport
        fields = [
            'id', 'report_number', 'report_type', 'status',
            'reporting_entity', 'period_start', 'period_end',
            'submission_deadline', 'submitted_at', 'submitted_by',
            'regulatory_body', 'report_ipfs_cid',
            'acknowledgement_reference', 'notes', 'created_at',
        ]
        read_only_fields = ['id', 'report_number', 'submitted_at', 'created_at']


class AMLScreeningSerializer(serializers.ModelSerializer):
    class Meta:
        model = AMLScreening
        fields = [
            'id', 'user', 'screening_type', 'result', 'match_score',
            'matched_name', 'list_source', 'is_reviewed',
            'reviewed_at', 'resolution', 'created_at',
        ]


class SARSerializer(serializers.ModelSerializer):
    class Meta:
        model = SuspiciousActivityReport
        fields = [
            'id', 'report_number', 'subject_user', 'reporter', 'status',
            'activity_date', 'activity_description', 'transaction_amount',
            'transaction_currency', 'suspicious_indicators',
            'filed_at', 'regulatory_reference', 'created_at',
        ]
        read_only_fields = ['id', 'report_number', 'filed_at', 'created_at']


# ─── VIEWS ────────────────────────────────────────────────────────────────────

def _is_compliance_user(user):
    return user.user_type in ('admin', 'regulator') or user.is_staff


class ComplianceRuleListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ComplianceRuleSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['category', 'severity', 'is_active']
    search_fields = ['code', 'name', 'regulatory_reference']

    def get_queryset(self):
        return ComplianceRule.objects.order_by('category', 'code')

    def create(self, request, *args, **kwargs):
        if not _is_compliance_user(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        return super().create(request, *args, **kwargs)


class ComplianceCheckListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ComplianceCheckSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['status', 'rule__category', 'is_automated']

    def get_queryset(self):
        if not _is_compliance_user(self.request.user):
            return ComplianceCheck.objects.filter(subject_user=self.request.user)
        qs = ComplianceCheck.objects.select_related('rule', 'subject_user').order_by('-created_at')
        obj_id = self.request.query_params.get('object_id')
        if obj_id:
            qs = qs.filter(subject_object_id=obj_id)
        return qs


class ComplianceCheckWaiveView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, check_id):
        if not _is_compliance_user(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            check = ComplianceCheck.objects.get(id=check_id)
        except ComplianceCheck.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        reason = request.data.get('reason', '')
        expires_at = request.data.get('expires_at')
        check.status = 'waived'
        check.waived_by = request.user
        check.waiver_reason = reason
        if expires_at:
            from datetime import datetime
            check.waiver_expires_at = datetime.fromisoformat(expires_at)
        check.save()
        AuditService.log(user=request.user, action='approve', resource_type='compliance_check', resource_id=str(check.id), request=request, after_state={'status': 'waived', 'reason': reason})
        return Response(ComplianceCheckSerializer(check).data)


class RunTransferComplianceView(APIView):
    """Run compliance checks for a transfer."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, transfer_id):
        from apps.certificates.models import OwnershipTransfer
        try:
            transfer = OwnershipTransfer.objects.get(id=transfer_id)
        except OwnershipTransfer.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        checks = ComplianceService.run_checks_for_transfer(transfer)
        failed = [c for c in checks if c.status in ('failed',)]
        warnings = [c for c in checks if c.status == 'warning']
        return Response({
            'transfer_id': str(transfer_id),
            'total_checks': len(checks),
            'passed': len(checks) - len(failed) - len(warnings),
            'failed': len(failed),
            'warnings': len(warnings),
            'blocking_failures': len([c for c in failed if c.rule.is_blocking]),
            'checks': ComplianceCheckSerializer(checks, many=True).data,
        })


class RegulatoryReportListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = RegulatoryReportSerializer

    def get_queryset(self):
        user = self.request.user
        if not _is_compliance_user(user):
            return RegulatoryReport.objects.filter(reporting_entity=user)
        return RegulatoryReport.objects.select_related('reporting_entity', 'submitted_by').order_by('-created_at')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = serializer.save(
            report_number=ComplianceService.generate_report_number(request.data.get('report_type', 'RPT')),
            reporting_entity=request.user,
        )
        AuditService.log(user=request.user, action='create', resource_type='regulatory_report', resource_id=str(report.id), request=request)
        return Response(RegulatoryReportSerializer(report).data, status=status.HTTP_201_CREATED)


class SubmitRegulatoryReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, report_id):
        try:
            report = RegulatoryReport.objects.get(id=report_id)
        except RegulatoryReport.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        if report.status not in ('draft', 'review'):
            return Response({'detail': f'Cannot submit report with status: {report.status}'}, status=status.HTTP_400_BAD_REQUEST)
        report.status = 'submitted'
        report.submitted_at = timezone.now()
        report.submitted_by = request.user
        report.save(update_fields=['status', 'submitted_at', 'submitted_by'])
        AuditService.log(user=request.user, action='create', resource_type='regulatory_report_submission', resource_id=str(report.id), request=request)
        return Response(RegulatoryReportSerializer(report).data)


class AMLScreeningListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = AMLScreeningSerializer

    def get_queryset(self):
        if not _is_compliance_user(self.request.user):
            return AMLScreening.objects.filter(user=self.request.user)
        return AMLScreening.objects.select_related('user').order_by('-created_at')


class RunSanctionsScreenView(APIView):
    """Trigger a fresh sanctions/PEP screen for a user."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from apps.accounts.models import User as UserModel
        user_id = request.data.get('user_id', str(request.user.id))
        try:
            target_user = UserModel.objects.get(id=user_id)
        except UserModel.DoesNotExist:
            return Response({'detail': 'User not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not _is_compliance_user(request.user) and str(request.user.id) != user_id:
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        result = ComplianceService.screen_for_sanctions(target_user)
        return Response(result)


class SARListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SARSerializer

    def get_queryset(self):
        if not _is_compliance_user(self.request.user):
            return SuspiciousActivityReport.objects.filter(reporter=self.request.user)
        return SuspiciousActivityReport.objects.select_related('subject_user', 'reporter').order_by('-created_at')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sar_number = f"SAR-{int(timezone.now().timestamp())}-{secrets.token_hex(4).upper()}"
        sar = serializer.save(
            report_number=sar_number,
            reporter=request.user,
            status='draft',
        )
        AuditService.log(user=request.user, action='create', resource_type='sar', resource_id=str(sar.id), request=request, is_sensitive=True)
        return Response(SARSerializer(sar).data, status=status.HTTP_201_CREATED)


class KYCApprovalView(APIView):
    """Admin/compliance officer approves/rejects KYC."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, submission_id):
        if not _is_compliance_user(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            submission = KYCSubmission.objects.get(id=submission_id)
        except KYCSubmission.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        decision = request.data.get('decision')  # 'approve' or 'reject'
        if decision == 'approve':
            submission.status = 'approved'
            submission.reviewed_by = request.user
            submission.reviewed_at = timezone.now()
            submission.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
            user = submission.user
            if submission.kyc_level > user.kyc_level:
                user.kyc_verified = True
                user.kyc_level = submission.kyc_level
                user.save(update_fields=['kyc_verified', 'kyc_level'])
            AuditService.log(user=request.user, action='approve', resource_type='kyc_submission', resource_id=str(submission.id), request=request)
            return Response({'message': 'KYC approved.', 'kyc_level': submission.kyc_level})
        elif decision == 'reject':
            reason = request.data.get('rejection_reason', '')
            submission.status = 'rejected'
            submission.rejection_reason = reason
            submission.reviewed_by = request.user
            submission.reviewed_at = timezone.now()
            submission.save(update_fields=['status', 'rejection_reason', 'reviewed_by', 'reviewed_at'])
            AuditService.log(user=request.user, action='reject', resource_type='kyc_submission', resource_id=str(submission.id), request=request)
            return Response({'message': 'KYC rejected.', 'reason': reason})
        return Response({'detail': 'decision must be "approve" or "reject"'}, status=status.HTTP_400_BAD_REQUEST)


class KYCPendingListView(generics.ListAPIView):
    """List pending KYC submissions for compliance review."""
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if not _is_compliance_user(self.request.user):
            return KYCSubmission.objects.none()
        return KYCSubmission.objects.filter(status='under_review').select_related('user').order_by('created_at')

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        from apps.accounts.serializers import KYCSubmissionSerializer
        return Response(KYCSubmissionSerializer(qs, many=True).data)


app_name = 'compliance'

urlpatterns = [
    path('rules/', ComplianceRuleListView.as_view(), name='rule_list'),
    path('checks/', ComplianceCheckListView.as_view(), name='check_list'),
    path('checks/<uuid:check_id>/waive/', ComplianceCheckWaiveView.as_view(), name='check_waive'),
    path('check-transfer/<uuid:transfer_id>/', RunTransferComplianceView.as_view(), name='run_transfer_checks'),
    path('reports/', RegulatoryReportListView.as_view(), name='report_list'),
    path('reports/<uuid:report_id>/submit/', SubmitRegulatoryReportView.as_view(), name='report_submit'),
    path('aml/screenings/', AMLScreeningListView.as_view(), name='aml_screening_list'),
    path('aml/screen/', RunSanctionsScreenView.as_view(), name='run_sanctions_screen'),
    path('sar/', SARListView.as_view(), name='sar_list'),
    path('kyc/pending/', KYCPendingListView.as_view(), name='kyc_pending'),
    path('kyc/<uuid:submission_id>/decision/', KYCApprovalView.as_view(), name='kyc_decision'),
]
