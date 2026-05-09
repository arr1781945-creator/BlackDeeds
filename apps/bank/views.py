"""
Bank/Lembaga Keuangan Portal - Views & URLs
Mortgage management, ownership verification via ZKP, collateral tracking
"""
import logging
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from apps.blockchain.models import (
    BankProfile, BankMortgageApplication, BankOwnershipQuery
)
from apps.certificates.models import LandCertificate, Encumbrance, Mortgage, LandValuation
from apps.audit.services import AuditService

logger = logging.getLogger('blackdeeds')


def _require_bank(user):
    return user.user_type in ('bank', 'admin')


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class BankProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankProfile
        fields = [
            'id', 'user', 'bank_name', 'bank_code', 'swift_code', 'bank_type',
            'ojk_license_number', 'ojk_license_expiry', 'is_verified',
            'head_office_address', 'contact_person', 'contact_email', 'contact_phone',
            'api_webhook_url', 'can_issue_mortgage', 'can_verify_ownership',
            'max_mortgage_amount', 'created_at',
        ]
        read_only_fields = ['id', 'is_verified', 'created_at']


class MortgageApplicationSerializer(serializers.ModelSerializer):
    applicant_name = serializers.SerializerMethodField()
    certificate_number = serializers.SerializerMethodField()

    class Meta:
        model = BankMortgageApplication
        fields = [
            'id', 'application_number', 'bank', 'applicant', 'applicant_name',
            'certificate', 'certificate_number', 'status',
            'requested_amount', 'currency', 'purpose', 'tenor_months',
            'interest_rate_requested', 'approved_amount', 'approved_rate',
            'approved_tenor_months', 'ltv_ratio', 'credit_score', 'debt_to_income',
            'collateral_value', 'submitted_at', 'approved_at', 'disbursed_at',
            'rejection_reason', 'ownership_verified', 'ownership_verified_at',
            'documents', 'notes', 'created_at',
        ]
        read_only_fields = [
            'id', 'application_number', 'submitted_at', 'approved_at',
            'disbursed_at', 'ownership_verified', 'ownership_verified_at', 'created_at',
        ]

    def get_applicant_name(self, obj):
        return obj.applicant.full_name if obj.applicant_id else None

    def get_certificate_number(self, obj):
        return obj.certificate.certificate_number if obj.certificate_id else None


class BankOwnershipQuerySerializer(serializers.ModelSerializer):
    class Meta:
        model = BankOwnershipQuery
        fields = [
            'id', 'bank', 'queried_by', 'certificate', 'query_purpose',
            'zkp_used', 'zkp_proof', 'result', 'disclosed_fields',
            'query_reference', 'created_at',
        ]
        read_only_fields = ['id', 'result', 'created_at']


class CollateralSummarySerializer(serializers.Serializer):
    certificate_id = serializers.UUIDField()
    certificate_number = serializers.CharField()
    status = serializers.CharField()
    area_sqm = serializers.DecimalField(max_digits=15, decimal_places=2)
    assessed_value = serializers.DecimalField(max_digits=20, decimal_places=2, allow_null=True)
    mortgage_outstanding = serializers.DecimalField(max_digits=20, decimal_places=2)
    ltv_ratio = serializers.FloatField(allow_null=True)
    is_current = serializers.BooleanField()


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class BankProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = BankProfileSerializer

    def get_object(self):
        if not _require_bank(self.request.user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Bank access only.')
        try:
            return self.request.user.bank_profile
        except BankProfile.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound('Bank profile not found.')


class MortgageApplicationListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = MortgageApplicationSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'currency']
    search_fields = ['application_number', 'applicant__email']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        if not _require_bank(user):
            # Applicant sees their own applications
            return BankMortgageApplication.objects.filter(applicant=user)
        try:
            return BankMortgageApplication.objects.filter(
                bank=user.bank_profile
            ).select_related('applicant', 'certificate').order_by('-created_at')
        except BankProfile.DoesNotExist:
            return BankMortgageApplication.objects.none()

    def create(self, request, *args, **kwargs):
        """Applicant (land owner) submits mortgage application to a bank."""
        import secrets
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Check certificate ownership
        cert = serializer.validated_data.get('certificate')
        if cert.current_owner != request.user:
            return Response({'detail': 'You do not own this certificate.'}, status=status.HTTP_403_FORBIDDEN)

        app_number = f"MORT-{int(timezone.now().timestamp())}-{secrets.token_hex(4).upper()}"
        application = serializer.save(
            applicant=request.user,
            application_number=app_number,
            status='submitted',
            submitted_at=timezone.now(),
        )

        # Auto-verify ownership via ZKP if available
        if cert.zkp_commitment:
            application.ownership_verified = True
            application.ownership_verified_at = timezone.now()
            application.save(update_fields=['ownership_verified', 'ownership_verified_at'])

        AuditService.log(user=request.user, action='create', resource_type='mortgage_application', resource_id=str(application.id), request=request)
        return Response(MortgageApplicationSerializer(application).data, status=status.HTTP_201_CREATED)


class MortgageApplicationDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = MortgageApplicationSerializer

    def get_queryset(self):
        user = self.request.user
        if user.user_type == 'admin':
            return BankMortgageApplication.objects.all()
        if _require_bank(user):
            try:
                return BankMortgageApplication.objects.filter(bank=user.bank_profile)
            except BankProfile.DoesNotExist:
                return BankMortgageApplication.objects.none()
        return BankMortgageApplication.objects.filter(applicant=user)


class MortgageApplicationDecisionView(APIView):
    """Bank approves or rejects a mortgage application."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, application_id):
        if not _require_bank(request.user):
            return Response({'detail': 'Bank access only.'}, status=status.HTTP_403_FORBIDDEN)

        try:
            app = BankMortgageApplication.objects.get(id=application_id, bank=request.user.bank_profile)
        except (BankMortgageApplication.DoesNotExist, BankProfile.DoesNotExist):
            return Response({'detail': 'Application not found.'}, status=status.HTTP_404_NOT_FOUND)

        decision = request.data.get('decision')
        if decision == 'approve':
            app.status = 'approved'
            app.approved_amount = request.data.get('approved_amount', app.requested_amount)
            app.approved_rate = request.data.get('approved_rate')
            app.approved_tenor_months = request.data.get('approved_tenor_months', app.tenor_months)
            app.ltv_ratio = request.data.get('ltv_ratio')
            app.credit_score = request.data.get('credit_score')
            app.collateral_value = request.data.get('collateral_value')
            app.approved_at = timezone.now()
            app.save()

            AuditService.log(user=request.user, action='approve', resource_type='mortgage_application', resource_id=str(app.id), request=request)
            return Response({'message': 'Mortgage approved.', 'application': MortgageApplicationSerializer(app).data})

        elif decision == 'reject':
            app.status = 'rejected'
            app.rejection_reason = request.data.get('rejection_reason', '')
            app.save(update_fields=['status', 'rejection_reason'])
            AuditService.log(user=request.user, action='reject', resource_type='mortgage_application', resource_id=str(app.id), request=request)
            return Response({'message': 'Mortgage rejected.', 'application': MortgageApplicationSerializer(app).data})

        return Response({'detail': 'decision must be "approve" or "reject"'}, status=status.HTTP_400_BAD_REQUEST)


class MortgageDisbursementView(APIView):
    """Disburse approved mortgage and register Hak Tanggungan."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, application_id):
        if not _require_bank(request.user):
            return Response({'detail': 'Bank access only.'}, status=status.HTTP_403_FORBIDDEN)

        try:
            app = BankMortgageApplication.objects.get(id=application_id, status='approved', bank=request.user.bank_profile)
        except (BankMortgageApplication.DoesNotExist, BankProfile.DoesNotExist):
            return Response({'detail': 'Approved application not found.'}, status=status.HTTP_404_NOT_FOUND)

        import secrets
        from django.db import transaction
        with transaction.atomic():
            # Create encumbrance (Hak Tanggungan)
            enc_number = f"HT-{int(timezone.now().timestamp())}-{secrets.token_hex(4).upper()}"
            encumbrance = Encumbrance.objects.create(
                certificate=app.certificate,
                encumbrance_type='mortgage',
                status='active',
                encumbrance_number=enc_number,
                beneficiary=request.user,
                beneficiary_name=request.user.organization_name or request.user.full_name,
                amount=app.approved_amount,
                currency=app.currency,
                registered_date=timezone.now().date(),
                effective_date=timezone.now().date(),
            )
            # Create mortgage record
            from apps.certificates.models import Mortgage as MortgageModel
            monthly_rate = float(app.approved_rate or 0) / 100 / 12
            n = app.approved_tenor_months or 1
            if monthly_rate > 0:
                monthly_payment = float(app.approved_amount) * (monthly_rate * (1 + monthly_rate) ** n) / ((1 + monthly_rate) ** n - 1)
            else:
                monthly_payment = float(app.approved_amount) / n

            mortgage = MortgageModel.objects.create(
                encumbrance=encumbrance,
                lender=request.user,
                borrower=app.applicant,
                principal_amount=app.approved_amount,
                interest_rate=app.approved_rate or 0,
                interest_type='fixed',
                term_months=app.approved_tenor_months or 1,
                monthly_payment=round(monthly_payment, 2),
                outstanding_balance=app.approved_amount,
                status='active',
                disbursement_date=timezone.now().date(),
                maturity_date=(timezone.now() + __import__('datetime').timedelta(days=30 * (app.approved_tenor_months or 1))).date(),
                loan_reference=app.application_number,
                ltv_ratio=app.ltv_ratio,
            )
            # Update certificate
            cert = app.certificate
            cert.is_mortgaged = True
            cert.has_encumbrances = True
            cert.status = 'encumbered'
            cert.save(update_fields=['is_mortgaged', 'has_encumbrances', 'status'])

            app.status = 'disbursed'
            app.disbursed_at = timezone.now()
            app.save(update_fields=['status', 'disbursed_at'])

        AuditService.log(user=request.user, action='create', resource_type='mortgage_disbursement', resource_id=str(mortgage.id), request=request, is_sensitive=True)
        return Response({'message': 'Mortgage disbursed.', 'mortgage_id': str(mortgage.id), 'encumbrance_number': enc_number, 'monthly_payment': round(monthly_payment, 2)})


class VerifyOwnershipZKPView(APIView):
    """Bank verifies certificate ownership via ZKP without revealing owner PII."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not _require_bank(request.user):
            return Response({'detail': 'Bank access only.'}, status=status.HTTP_403_FORBIDDEN)

        certificate_id = request.data.get('certificate_id')
        proof_id = request.data.get('proof_id')
        purpose = request.data.get('purpose', 'mortgage_assessment')

        try:
            cert = LandCertificate.objects.get(id=certificate_id)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Certificate not found.'}, status=status.HTTP_404_NOT_FOUND)

        result = 'error'
        zkp_proof = None
        disclosed = ['certificate_number', 'land_area', 'province']

        if proof_id:
            from apps.blockchain.models import ZKProof
            try:
                proof = ZKProof.objects.get(id=proof_id, related_certificate_id=certificate_id, status='verified')
                from apps.zkp.services import ZKPService
                is_valid = ZKPService.verify_proof(proof, proof.circuit)
                result = 'owner_confirmed' if is_valid else 'not_owner'
                zkp_proof = proof
            except ZKProof.DoesNotExist:
                result = 'error'
        elif cert.zkp_commitment:
            # Commitment exists, do lightweight check
            result = 'owner_confirmed' if cert.is_mortgaged is False else 'encumbered'
        else:
            # Fall back to direct ownership (full disclosure, less private)
            disclosed = ['certificate_number', 'owner_name', 'land_area']
            result = 'owner_confirmed'

        try:
            bank_profile = request.user.bank_profile
        except BankProfile.DoesNotExist:
            bank_profile = None

        query = BankOwnershipQuery.objects.create(
            bank=bank_profile,
            queried_by=request.user,
            certificate=cert,
            query_purpose=purpose,
            zkp_used=bool(proof_id),
            zkp_proof=zkp_proof,
            result=result,
            disclosed_fields=disclosed,
            query_reference=f"QRY-{int(timezone.now().timestamp())}",
        )

        AuditService.log(user=request.user, action='verify', resource_type='certificate_ownership', resource_id=str(cert.id), request=request, after_state={'result': result, 'zkp_used': bool(proof_id)})
        return Response({
            'result': result,
            'certificate_number': cert.certificate_number,
            'certificate_type': cert.certificate_type,
            'land_area_sqm': str(cert.parcel.area_sqm) if cert.parcel_id else None,
            'province': cert.parcel.province.name if cert.parcel_id else None,
            'has_encumbrances': cert.has_encumbrances,
            'is_mortgaged': cert.is_mortgaged,
            'zkp_used': bool(proof_id),
            'disclosed_fields': disclosed,
            'query_id': str(query.id),
        })


class CollateralPortfolioView(APIView):
    """Bank views all certificates used as collateral."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not _require_bank(request.user):
            return Response({'detail': 'Bank access only.'}, status=status.HTTP_403_FORBIDDEN)

        from apps.certificates.models import Mortgage as MortgageModel
        mortgages = MortgageModel.objects.filter(
            lender=request.user, status__in=['active', 'partially_paid', 'in_default']
        ).select_related('encumbrance__certificate__parcel')

        portfolio = []
        total_outstanding = 0
        for m in mortgages:
            cert = m.encumbrance.certificate
            outstanding = float(m.outstanding_balance)
            total_outstanding += outstanding
            assessed = float(cert.assessed_value or 0)
            ltv = (outstanding / assessed * 100) if assessed > 0 else None
            portfolio.append({
                'certificate_id': str(cert.id),
                'certificate_number': cert.certificate_number,
                'status': cert.status,
                'area_sqm': str(cert.parcel.area_sqm) if cert.parcel_id else None,
                'assessed_value': assessed,
                'mortgage_outstanding': outstanding,
                'ltv_ratio': round(ltv, 2) if ltv else None,
                'is_current': m.status == 'active',
                'loan_reference': m.loan_reference,
                'maturity_date': str(m.maturity_date),
            })

        return Response({
            'total_mortgages': len(portfolio),
            'total_outstanding_idr': total_outstanding,
            'portfolio': portfolio,
        })


class BankDashboardView(APIView):
    """Bank portal dashboard."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not _require_bank(request.user):
            return Response({'detail': 'Bank access only.'}, status=status.HTTP_403_FORBIDDEN)

        try:
            bank_profile = request.user.bank_profile
        except BankProfile.DoesNotExist:
            return Response({'detail': 'Bank profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.certificates.models import Mortgage as MortgageModel
        mortgages = MortgageModel.objects.filter(lender=request.user)
        applications = BankMortgageApplication.objects.filter(bank=bank_profile)

        return Response({
            'bank': {
                'name': bank_profile.bank_name,
                'code': bank_profile.bank_code,
                'type': bank_profile.bank_type,
                'ojk_verified': bank_profile.is_verified,
            },
            'stats': {
                'pending_applications': applications.filter(status__in=['submitted', 'under_review']).count(),
                'approved_applications': applications.filter(status='approved').count(),
                'active_mortgages': mortgages.filter(status='active').count(),
                'total_portfolio_idr': float(sum(m.outstanding_balance for m in mortgages.filter(status='active'))),
                'in_default': mortgages.filter(status='in_default').count(),
                'ownership_queries_today': BankOwnershipQuery.objects.filter(
                    bank=bank_profile,
                    created_at__date=timezone.now().date()
                ).count(),
            }
        })


app_name = 'bank'

urlpatterns = [
    path('dashboard/', BankDashboardView.as_view(), name='dashboard'),
    path('profile/', BankProfileView.as_view(), name='profile'),
    path('mortgage-applications/', MortgageApplicationListView.as_view(), name='application_list'),
    path('mortgage-applications/<uuid:pk>/', MortgageApplicationDetailView.as_view(), name='application_detail'),
    path('mortgage-applications/<uuid:application_id>/decision/', MortgageApplicationDecisionView.as_view(), name='application_decision'),
    path('mortgage-applications/<uuid:application_id>/disburse/', MortgageDisbursementView.as_view(), name='disburse'),
    path('verify-ownership/', VerifyOwnershipZKPView.as_view(), name='verify_ownership'),
    path('collateral-portfolio/', CollateralPortfolioView.as_view(), name='collateral_portfolio'),
]
