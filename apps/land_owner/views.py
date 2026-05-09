"""
Individual/Land Owner Portal - Views & URLs
Certificate management, transfer initiation, ZKP, mortgage monitoring
"""
import logging
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.certificates.models import (
    LandCertificate, OwnershipRecord, OwnershipTransfer,
    CertificateVerification, LandDispute, Encumbrance, LandValuation
)
from apps.audit.services import AuditService
from apps.certificates.views import (
    LandCertificateListSerializer, LandCertificateDetailSerializer,
    OwnershipTransferSerializer, EncumbranceSerializer
)

logger = logging.getLogger('blackdeeds')


def _require_land_owner(user):
    return user.user_type in ('land_owner', 'admin')


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class LandOwnerDashboardSerializer(serializers.Serializer):
    total_certificates = serializers.IntegerField()
    active_certificates = serializers.IntegerField()
    encumbered_certificates = serializers.IntegerField()
    pending_transfers = serializers.IntegerField()
    total_land_area_sqm = serializers.DecimalField(max_digits=20, decimal_places=2)
    estimated_value = serializers.DecimalField(max_digits=25, decimal_places=2)
    certificates = LandCertificateListSerializer(many=True)


class LandDisputeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LandDispute
        fields = [
            'id', 'dispute_number', 'certificate', 'dispute_type', 'status',
            'claimant', 'respondent', 'description', 'evidence_ipfs_cids',
            'filed_date', 'resolution_date', 'resolution_description',
            'court_reference', 'mediator', 'created_at',
        ]
        read_only_fields = ['id', 'dispute_number', 'created_at']


class MortgageSummarySerializer(serializers.ModelSerializer):
    lender_name = serializers.SerializerMethodField()
    certificate_number = serializers.SerializerMethodField()

    class Meta:
        from apps.certificates.models import Mortgage
        model = Mortgage
        fields = [
            'id', 'principal_amount', 'interest_rate', 'interest_type',
            'term_months', 'monthly_payment', 'outstanding_balance',
            'status', 'disbursement_date', 'maturity_date', 'loan_reference',
            'ltv_ratio', 'lender_name', 'certificate_number',
        ]

    def get_lender_name(self, obj):
        return obj.lender.organization_name or obj.lender.full_name if obj.lender_id else None

    def get_certificate_number(self, obj):
        try:
            return obj.encumbrance.certificate.certificate_number
        except Exception:
            return None


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class LandOwnerDashboardView(APIView):
    """Main dashboard for land owners."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not _require_land_owner(user):
            return Response({'detail': 'Land owner access only.'}, status=status.HTTP_403_FORBIDDEN)

        certs = LandCertificate.objects.filter(current_owner=user)
        active_certs = certs.filter(status='active')
        encumbered = certs.filter(status='encumbered')
        pending_transfers = OwnershipTransfer.objects.filter(
            previous_owner=user, status__in=['initiated', 'pending_notary', 'notary_approved', 'pending_bpn']
        ).count()

        total_area = sum(c.parcel.area_sqm for c in certs.select_related('parcel') if c.parcel_id)
        estimated_value = sum(float(c.assessed_value or 0) for c in certs)

        return Response({
            'user': {
                'full_name': user.full_name,
                'email': user.email,
                'kyc_verified': user.kyc_verified,
                'kyc_level': user.kyc_level,
                'mfa_enabled': user.is_mfa_enabled,
            },
            'stats': {
                'total_certificates': certs.count(),
                'active_certificates': active_certs.count(),
                'encumbered_certificates': encumbered.count(),
                'pending_transfers': pending_transfers,
                'total_land_area_sqm': float(total_area),
                'estimated_portfolio_value': estimated_value,
            },
            'recent_certificates': LandCertificateListSerializer(certs.order_by('-created_at')[:5], many=True).data,
        })


class MyCertificatesView(generics.ListAPIView):
    """All certificates owned by the authenticated user."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandCertificateListSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['certificate_number', 'certificate_type']
    ordering_fields = ['created_at', 'registration_date']
    ordering = ['-created_at']

    def get_queryset(self):
        return LandCertificate.objects.filter(
            current_owner=self.request.user
        ).select_related('parcel', 'current_owner').order_by('-created_at')


class MyCertificateDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandCertificateDetailSerializer

    def get_queryset(self):
        return LandCertificate.objects.filter(current_owner=self.request.user)


class MyTransfersView(generics.ListAPIView):
    """All transfers involving the authenticated user."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = OwnershipTransferSerializer

    def get_queryset(self):
        user = self.request.user
        from django.db.models import Q
        return OwnershipTransfer.objects.filter(
            Q(previous_owner=user) | Q(new_owner=user)
        ).select_related('certificate', 'previous_owner', 'new_owner').order_by('-created_at')


class InitiateTransferView(APIView):
    """Land owner initiates a transfer."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not _require_land_owner(request.user):
            return Response({'detail': 'Land owner access only.'}, status=status.HTTP_403_FORBIDDEN)

        cert_id = request.data.get('certificate_id')
        try:
            cert = LandCertificate.objects.get(id=cert_id, current_owner=request.user)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Certificate not found or not owned by you.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.certificates.views import OwnershipTransferCreateSerializer, CertificateService
        from django.db import transaction

        serializer = OwnershipTransferCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            transfer = serializer.save(
                previous_owner=request.user,
                status='initiated',
                transfer_reference=CertificateService.generate_transfer_reference(),
            )
            if transfer.transaction_amount:
                costs = CertificateService.calculate_transfer_costs(transfer)
                for field, val in costs.items():
                    setattr(transfer, field, val)
                transfer.save()

        AuditService.log(user=request.user, action='create', resource_type='ownership_transfer', resource_id=str(transfer.id), resource_label=transfer.transfer_reference, request=request)
        return Response(OwnershipTransferSerializer(transfer).data, status=status.HTTP_201_CREATED)


class GenerateOwnershipProofView(APIView):
    """Land owner generates ZKP for their certificate."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, certificate_id):
        try:
            cert = LandCertificate.objects.get(id=certificate_id, current_owner=request.user)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Certificate not found or not owned by you.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.zkp.services import ZKPService, ZKProof, ZKPCircuit
        circuit = ZKPCircuit.objects.filter(circuit_type='ownership', is_active=True).first()
        if not circuit:
            return Response({'detail': 'ZKP circuit not available.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        proof_result = ZKPService.generate_ownership_proof(request.user, cert)
        proof = ZKProof.objects.create(
            circuit=circuit,
            prover=request.user,
            status='verified',
            proof_data=proof_result['proof_data'],
            public_inputs=proof_result['public_inputs'],
            public_signals=proof_result['public_signals'],
            commitment=proof_result['commitment'],
            nullifier=proof_result['nullifier'],
            proof_hash=proof_result['proof_hash'],
            generated_at=timezone.now(),
            verified_at=timezone.now(),
            expires_at=timezone.now() + __import__('datetime').timedelta(days=30),
            purpose='land_owner_portal',
            related_certificate_id=cert.id,
        )
        if not cert.zkp_commitment:
            cert.zkp_commitment = proof.commitment
            cert.zkp_nullifier = proof.nullifier
            cert.save(update_fields=['zkp_commitment', 'zkp_nullifier'])

        AuditService.log(user=request.user, action='zkp_generate', resource_type='land_certificate', resource_id=str(cert.id), request=request)
        return Response({
            'message': 'Ownership proof generated.',
            'proof_id': str(proof.id),
            'commitment': proof.commitment,
            'expires_at': str(proof.expires_at),
            'certificate_number': cert.certificate_number,
            'public_inputs': proof.public_inputs,
        }, status=status.HTTP_201_CREATED)


class MyEncumbrancesView(generics.ListAPIView):
    """Encumbrances on owner's certificates."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = EncumbranceSerializer

    def get_queryset(self):
        user_cert_ids = LandCertificate.objects.filter(current_owner=self.request.user).values_list('id', flat=True)
        return Encumbrance.objects.filter(certificate_id__in=user_cert_ids, status='active').select_related('certificate')


class MyMortgagesView(generics.ListAPIView):
    """Active mortgages for the land owner."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = MortgageSummarySerializer

    def get_queryset(self):
        from apps.certificates.models import Mortgage
        return Mortgage.objects.filter(borrower=self.request.user).select_related('lender', 'encumbrance__certificate').order_by('-disbursement_date')


class FileDisputeView(generics.CreateAPIView):
    """Land owner files a land dispute."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandDisputeSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        import secrets
        dispute_number = f"DSP-{int(timezone.now().timestamp())}-{secrets.token_hex(4).upper()}"
        dispute = serializer.save(
            claimant=request.user,
            dispute_number=dispute_number,
            status='filed',
        )
        # Flag certificate
        cert = dispute.certificate
        cert.has_disputes = True
        cert.status = 'disputed'
        cert.save(update_fields=['has_disputes', 'status'])
        AuditService.log(user=request.user, action='create', resource_type='land_dispute', resource_id=str(dispute.id), resource_label=dispute_number, request=request)
        return Response(LandDisputeSerializer(dispute).data, status=status.HTTP_201_CREATED)


class MyDisputesView(generics.ListAPIView):
    """Land owner's filed disputes."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandDisputeSerializer

    def get_queryset(self):
        from django.db.models import Q
        return LandDispute.objects.filter(
            Q(claimant=self.request.user) | Q(respondent=self.request.user)
        ).select_related('certificate').order_by('-created_at')


class VerifyCertificateView(APIView):
    """Land owner verifies their own certificate authenticity."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, certificate_id):
        try:
            cert = LandCertificate.objects.get(id=certificate_id, current_owner=request.user)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Not found or not your certificate.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.certificates.views import CertificateService
        results = CertificateService.verify_certificate_integrity(cert)
        AuditService.log(user=request.user, action='verify', resource_type='land_certificate', resource_id=str(cert.id), request=request)
        return Response({'certificate_number': cert.certificate_number, 'verification': results})


app_name = 'land_owner'

urlpatterns = [
    path('dashboard/', LandOwnerDashboardView.as_view(), name='dashboard'),
    path('certificates/', MyCertificatesView.as_view(), name='my_certificates'),
    path('certificates/<uuid:pk>/', MyCertificateDetailView.as_view(), name='certificate_detail'),
    path('certificates/<uuid:certificate_id>/verify/', VerifyCertificateView.as_view(), name='verify_certificate'),
    path('certificates/<uuid:certificate_id>/generate-proof/', GenerateOwnershipProofView.as_view(), name='generate_proof'),
    path('transfers/', MyTransfersView.as_view(), name='my_transfers'),
    path('transfers/initiate/', InitiateTransferView.as_view(), name='initiate_transfer'),
    path('encumbrances/', MyEncumbrancesView.as_view(), name='my_encumbrances'),
    path('mortgages/', MyMortgagesView.as_view(), name='my_mortgages'),
    path('disputes/', MyDisputesView.as_view(), name='my_disputes'),
    path('disputes/file/', FileDisputeView.as_view(), name='file_dispute'),
]
