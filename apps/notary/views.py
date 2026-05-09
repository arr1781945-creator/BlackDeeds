"""
Notary/PPAT Portal - Views & URLs
Full notary workflow: certificate issuance, deed management, transfer verification
"""
import logging
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from apps.blockchain.models import NotaryProfile, NotaryDeed, NotaryVerification
from apps.certificates.models import LandCertificate, OwnershipTransfer, TransferApproval
from apps.audit.services import AuditService
from apps.accounts.services import PQCCryptographyService

logger = logging.getLogger('blackdeeds')


def _require_notary(user):
    return user.user_type in ('notary', 'admin')


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class NotaryProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = NotaryProfile
        fields = [
            'id', 'user', 'user_email', 'user_name',
            'license_number', 'license_type', 'appointment_decree',
            'status', 'office_address', 'office_phone', 'office_name',
            'stamp_number', 'association_membership',
            'license_start_date', 'license_expiry_date',
            'total_deeds_issued', 'is_ppat', 'verified_by_ministry',
            'digital_stamp_ipfs_cid', 'created_at',
        ]
        read_only_fields = ['id', 'total_deeds_issued', 'verified_by_ministry', 'created_at']

    def get_user_email(self, obj):
        return obj.user.email if obj.user_id else None

    def get_user_name(self, obj):
        return obj.user.full_name if obj.user_id else None


class NotaryDeedSerializer(serializers.ModelSerializer):
    notary_name = serializers.SerializerMethodField()
    certificate_number = serializers.SerializerMethodField()

    class Meta:
        model = NotaryDeed
        fields = [
            'id', 'notary', 'notary_name', 'deed_number', 'deed_type', 'status',
            'deed_date', 'parties', 'witnesses',
            'certificate', 'certificate_number', 'transfer',
            'deed_ipfs_cid', 'deed_hash', 'pqc_signature',
            'signed_at', 'registered_at', 'registration_number',
            'transaction_value', 'deed_fee', 'notes', 'created_at',
        ]
        read_only_fields = ['id', 'deed_hash', 'pqc_signature', 'signed_at', 'created_at']

    def get_notary_name(self, obj):
        return obj.notary.user.full_name if obj.notary_id else None

    def get_certificate_number(self, obj):
        return obj.certificate.certificate_number if obj.certificate_id else None


class NotaryVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotaryVerification
        fields = [
            'id', 'notary', 'certificate', 'transfer', 'status',
            'verification_date', 'checklist', 'findings',
            'approved_at', 'rejected_at', 'rejection_reason',
            'revision_notes', 'fee_charged', 'created_at',
        ]
        read_only_fields = ['id', 'approved_at', 'rejected_at', 'created_at']


class TransferApprovalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferApproval
        fields = [
            'id', 'transfer', 'approver_role', 'approver', 'status',
            'approval_order', 'approved_at', 'comments', 'rejection_reason',
            'pqc_signature', 'created_at',
        ]
        read_only_fields = ['id', 'approved_at', 'created_at']


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class NotaryProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotaryProfileSerializer

    def get_object(self):
        if not _require_notary(self.request.user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Notary access only.')
        try:
            return self.request.user.notary_profile
        except NotaryProfile.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound('Notary profile not found. Contact admin.')


class NotaryProfileCreateView(APIView):
    """Admin creates notary profile for a user."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if request.user.user_type != 'admin' and not request.user.is_staff:
            return Response({'detail': 'Admin only.'}, status=status.HTTP_403_FORBIDDEN)
        from apps.accounts.models import User as UserModel
        user_id = request.data.get('user_id')
        try:
            target_user = UserModel.objects.get(id=user_id, user_type='notary')
        except UserModel.DoesNotExist:
            return Response({'detail': 'Notary user not found.'}, status=status.HTTP_404_NOT_FOUND)
        if hasattr(target_user, 'notary_profile'):
            return Response({'detail': 'Notary profile already exists.'}, status=status.HTTP_400_BAD_REQUEST)
        serializer = NotaryProfileSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        profile = serializer.save(user=target_user)
        AuditService.log(user=request.user, action='create', resource_type='notary_profile', resource_id=str(profile.id), request=request)
        return Response(NotaryProfileSerializer(profile).data, status=status.HTTP_201_CREATED)


class NotaryDeedListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotaryDeedSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['deed_type', 'status']
    search_fields = ['deed_number', 'registration_number']
    ordering_fields = ['deed_date', 'created_at']
    ordering = ['-deed_date']

    def get_queryset(self):
        user = self.request.user
        if not _require_notary(user):
            return NotaryDeed.objects.none()
        if user.user_type == 'admin':
            return NotaryDeed.objects.select_related('notary__user', 'certificate', 'transfer').all()
        try:
            return NotaryDeed.objects.filter(notary=user.notary_profile).select_related('certificate', 'transfer')
        except NotaryProfile.DoesNotExist:
            return NotaryDeed.objects.none()


class NotaryDeedCreateView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotaryDeedSerializer

    def create(self, request, *args, **kwargs):
        if not _require_notary(request.user):
            return Response({'detail': 'Notary access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            notary_profile = request.user.notary_profile
        except NotaryProfile.DoesNotExist:
            return Response({'detail': 'Notary profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        deed = serializer.save(notary=notary_profile, status='draft')
        # Increment deed counter
        notary_profile.total_deeds_issued += 1
        notary_profile.save(update_fields=['total_deeds_issued'])
        AuditService.log(user=request.user, action='create', resource_type='notary_deed', resource_id=str(deed.id), resource_label=deed.deed_number, request=request)
        return Response(NotaryDeedSerializer(deed).data, status=status.HTTP_201_CREATED)


class NotaryDeedSignView(APIView):
    """Notary digitally signs a deed with PQC."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, deed_id):
        if not _require_notary(request.user):
            return Response({'detail': 'Notary access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            deed = NotaryDeed.objects.get(id=deed_id, notary=request.user.notary_profile)
        except (NotaryDeed.DoesNotExist, NotaryProfile.DoesNotExist):
            return Response({'detail': 'Deed not found.'}, status=status.HTTP_404_NOT_FOUND)
        if deed.status != 'draft':
            return Response({'detail': f'Deed status "{deed.status}" cannot be signed.'}, status=status.HTTP_400_BAD_REQUEST)

        # Hash the deed content
        import hashlib, json
        deed_content = json.dumps({
            'deed_number': deed.deed_number,
            'deed_type': deed.deed_type,
            'deed_date': str(deed.deed_date),
            'parties': deed.parties,
            'transaction_value': str(deed.transaction_value),
        }, sort_keys=True).encode()
        deed_hash = hashlib.sha256(deed_content).hexdigest()

        # Sign with notary's PQC key
        pqc_sig = ''
        try:
            from apps.accounts.models import PQCKeyPair
            key = PQCKeyPair.objects.filter(user=request.user, purpose='signing', is_active=True).first()
            if key:
                parts = key.private_key_encrypted.split(':')
                if len(parts) == 2:
                    priv_bytes = PQCCryptographyService.decrypt_from_storage(parts[0], parts[1])
                    pqc_sig = PQCCryptographyService.sign(priv_bytes.decode(), deed_content, key.algorithm)
        except Exception as e:
            logger.error(f"PQC sign error: {e}")

        deed.deed_hash = deed_hash
        deed.pqc_signature = pqc_sig
        deed.status = 'signed'
        deed.signed_at = timezone.now()
        deed.save(update_fields=['deed_hash', 'pqc_signature', 'status', 'signed_at'])

        # Also upload deed to IPFS
        try:
            from apps.ipfs_storage.services import IPFSService
            cid = IPFSService.upload(deed_content, file_name=f"deed_{deed.deed_number}.json")
            deed.deed_ipfs_cid = cid
            deed.save(update_fields=['deed_ipfs_cid'])
        except Exception as e:
            logger.error(f"Deed IPFS upload failed: {e}")

        AuditService.log(user=request.user, action='sign', resource_type='notary_deed', resource_id=str(deed.id), resource_label=deed.deed_number, request=request, is_sensitive=True, after_state={'deed_hash': deed_hash, 'pqc_signed': bool(pqc_sig)})
        return Response({'message': 'Deed signed successfully.', 'deed_hash': deed_hash, 'pqc_signed': bool(pqc_sig), 'deed': NotaryDeedSerializer(deed).data})


class NotaryVerificationListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotaryVerificationSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['status']

    def get_queryset(self):
        if not _require_notary(self.request.user):
            return NotaryVerification.objects.none()
        try:
            return NotaryVerification.objects.filter(notary=self.request.user.notary_profile).select_related('certificate', 'transfer').order_by('-verification_date')
        except NotaryProfile.DoesNotExist:
            return NotaryVerification.objects.none()


class NotaryVerifyCertificateView(APIView):
    """Notary verifies a certificate for transfer approval."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, transfer_id):
        if not _require_notary(request.user):
            return Response({'detail': 'Notary access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            transfer = OwnershipTransfer.objects.get(id=transfer_id)
            notary_profile = request.user.notary_profile
        except (OwnershipTransfer.DoesNotExist, NotaryProfile.DoesNotExist):
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        decision = request.data.get('decision', 'approved')  # 'approved' or 'rejected'
        findings = request.data.get('findings', '')
        checklist = request.data.get('checklist', {})
        fee = request.data.get('fee_charged')

        # Create verification record
        verification = NotaryVerification.objects.create(
            notary=notary_profile,
            certificate=transfer.certificate,
            transfer=transfer,
            status=decision,
            checklist=checklist,
            findings=findings,
            approved_at=timezone.now() if decision == 'approved' else None,
            rejected_at=timezone.now() if decision == 'rejected' else None,
            rejection_reason=request.data.get('rejection_reason', ''),
            fee_charged=fee,
        )

        # Update corresponding transfer approval
        TransferApproval.objects.filter(
            transfer=transfer, approver_role='notary', status='pending'
        ).update(
            status=decision,
            approver=request.user,
            approved_at=timezone.now(),
            comments=findings,
        )

        # Update transfer status
        if decision == 'approved':
            transfer.status = 'notary_approved'
            transfer.notary = request.user
            transfer.save(update_fields=['status', 'notary'])
        elif decision == 'rejected':
            transfer.status = 'cancelled'
            transfer.cancellation_reason = f"Notary rejected: {request.data.get('rejection_reason', '')}"
            transfer.save(update_fields=['status', 'cancellation_reason'])

        AuditService.log(user=request.user, action='approve' if decision == 'approved' else 'reject', resource_type='ownership_transfer', resource_id=str(transfer.id), request=request, after_state={'decision': decision})
        return Response({'message': f'Transfer {decision}.', 'verification': NotaryVerificationSerializer(verification).data})


class NotaryPendingTransfersView(generics.ListAPIView):
    """Transfers pending notary review."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TransferApprovalSerializer

    def get_queryset(self):
        if not _require_notary(self.request.user):
            return TransferApproval.objects.none()
        return TransferApproval.objects.filter(
            approver_role='notary', status='pending'
        ).select_related('transfer__certificate', 'transfer__previous_owner', 'transfer__new_owner').order_by('-created_at')


class NotaryDashboardView(APIView):
    """Notary portal dashboard statistics."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not _require_notary(request.user):
            return Response({'detail': 'Notary access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            profile = request.user.notary_profile
        except NotaryProfile.DoesNotExist:
            return Response({'detail': 'Profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.certificates.models import LandCertificate as LC, OwnershipTransfer as OT
        return Response({
            'profile': {
                'license_number': profile.license_number,
                'license_type': profile.license_type,
                'status': profile.status,
                'total_deeds_issued': profile.total_deeds_issued,
                'license_expiry': str(profile.license_expiry_date) if profile.license_expiry_date else None,
            },
            'stats': {
                'pending_verifications': TransferApproval.objects.filter(approver_role='notary', status='pending').count(),
                'deeds_this_month': NotaryDeed.objects.filter(
                    notary=profile,
                    created_at__month=timezone.now().month,
                    created_at__year=timezone.now().year,
                ).count(),
                'certificates_issued': LC.objects.filter(issuing_notary=request.user).count(),
                'active_transfers': OT.objects.filter(notary=request.user, status__in=['pending_notary', 'notary_approved']).count(),
            }
        })


app_name = 'notary'

urlpatterns = [
    path('dashboard/', NotaryDashboardView.as_view(), name='dashboard'),
    path('profile/', NotaryProfileView.as_view(), name='profile'),
    path('profile/create/', NotaryProfileCreateView.as_view(), name='profile_create'),
    path('deeds/', NotaryDeedListView.as_view(), name='deed_list'),
    path('deeds/create/', NotaryDeedCreateView.as_view(), name='deed_create'),
    path('deeds/<uuid:deed_id>/sign/', NotaryDeedSignView.as_view(), name='deed_sign'),
    path('verifications/', NotaryVerificationListView.as_view(), name='verification_list'),
    path('verify-transfer/<uuid:transfer_id>/', NotaryVerifyCertificateView.as_view(), name='verify_transfer'),
    path('pending-transfers/', NotaryPendingTransfersView.as_view(), name='pending_transfers'),
]
