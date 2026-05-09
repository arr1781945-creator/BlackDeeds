"""
Certificates - Serializers, Services, Views, URLs
"""
import hashlib
import secrets
import logging
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, generics, status, permissions, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.viewsets import ModelViewSet
from django_filters.rest_framework import DjangoFilterBackend
from django.urls import path

from .models import (
    LandParcel, LandCertificate, CertificateDocument, OwnershipRecord,
    OwnershipTransfer, TransferDocument, TransferApproval, Encumbrance,
    Mortgage, LandDispute, LandValuation, CertificateVerification,
    Province, Regency, District, Village, LandZone,
)
from apps.audit.services import AuditService

logger = logging.getLogger('blackdeeds')


# ─── SERIALIZERS ─────────────────────────────────────────────────────────────

class ProvinceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Province
        fields = ['id', 'code', 'name', 'bps_code', 'is_active']


class RegencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Regency
        fields = ['id', 'code', 'name', 'bps_code', 'province', 'is_active']


class DistrictSerializer(serializers.ModelSerializer):
    class Meta:
        model = District
        fields = ['id', 'code', 'name', 'regency', 'is_active']


class VillageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Village
        fields = ['id', 'code', 'name', 'district', 'is_active']


class LandParcelSerializer(serializers.ModelSerializer):
    province_name = serializers.SerializerMethodField()
    regency_name = serializers.SerializerMethodField()

    class Meta:
        model = LandParcel
        fields = [
            'id', 'parcel_id', 'status', 'province', 'province_name',
            'regency', 'regency_name', 'district', 'village', 'address',
            'postal_code', 'block_number', 'lot_number',
            'area_sqm', 'perimeter_m', 'topography', 'land_use',
            'has_buildings', 'building_area_sqm',
            'latitude', 'longitude', 'boundary_coordinates',
            'surveyed_at', 'surveyor_name', 'bpn_reference',
            'bpn_registration_date', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_province_name(self, obj):
        return obj.province.name if obj.province_id else None

    def get_regency_name(self, obj):
        return obj.regency.name if obj.regency_id else None


class CertificateDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = CertificateDocument
        fields = [
            'id', 'certificate', 'document_type', 'document_name',
            'document_number', 'document_date', 'ipfs_cid',
            'file_size_bytes', 'mime_type', 'original_filename',
            'sha256_hash', 'is_verified', 'verified_at',
            'version', 'is_current_version', 'description', 'created_at',
        ]
        read_only_fields = ['id', 'ipfs_cid', 'sha256_hash', 'is_verified', 'verified_at', 'created_at']


class LandCertificateListSerializer(serializers.ModelSerializer):
    owner_name = serializers.SerializerMethodField()
    parcel_area = serializers.SerializerMethodField()

    class Meta:
        model = LandCertificate
        fields = [
            'id', 'certificate_number', 'certificate_type', 'status',
            'owner_name', 'parcel_area', 'issue_date', 'registration_date',
            'ipfs_cid', 'nft_token_id', 'blockchain_network',
            'has_disputes', 'has_encumbrances', 'is_mortgaged',
            'anti_forgery_verified', 'created_at',
        ]

    def get_owner_name(self, obj):
        return obj.current_owner.full_name if obj.current_owner else None

    def get_parcel_area(self, obj):
        return str(obj.parcel.area_sqm) if obj.parcel_id else None


class LandCertificateDetailSerializer(serializers.ModelSerializer):
    parcel = LandParcelSerializer(read_only=True)
    documents = CertificateDocumentSerializer(many=True, read_only=True)
    owner_name = serializers.SerializerMethodField()
    notary_name = serializers.SerializerMethodField()

    class Meta:
        model = LandCertificate
        fields = [
            'id', 'certificate_number', 'certificate_type', 'status',
            'parcel', 'current_owner', 'owner_name',
            'issuing_notary', 'notary_name', 'issuing_office',
            'issue_date', 'registration_date', 'expiry_date', 'last_verified_date',
            'original_document_hash', 'current_document_hash',
            'ipfs_cid', 'ipfs_encrypted', 'ipfs_pinned',
            'blockchain_network', 'blockchain_tx_hash', 'blockchain_block_number',
            'nft_token_id', 'nft_contract_address', 'blockchain_minted_at',
            'pqc_signature', 'pqc_signature_algorithm', 'pqc_signer_key_fingerprint',
            'zkp_commitment', 'zkp_nullifier',
            'assessed_value', 'assessed_value_date', 'njop_value', 'currency',
            'rights_duration_years', 'rights_conditions', 'land_use_permission',
            'has_disputes', 'has_encumbrances', 'is_mortgaged',
            'anti_forgery_verified', 'anti_forgery_verified_at',
            'notes', 'documents', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'ipfs_cid', 'blockchain_tx_hash', 'blockchain_block_number',
            'nft_token_id', 'pqc_signature', 'zkp_commitment', 'zkp_nullifier',
            'anti_forgery_verified', 'created_at', 'updated_at',
        ]

    def get_owner_name(self, obj):
        return obj.current_owner.full_name if obj.current_owner else None

    def get_notary_name(self, obj):
        return obj.issuing_notary.full_name if obj.issuing_notary else None


class LandCertificateCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LandCertificate
        fields = [
            'certificate_number', 'certificate_type', 'parcel',
            'current_owner', 'issuing_notary', 'issuing_office',
            'issue_date', 'registration_date', 'expiry_date',
            'assessed_value', 'njop_value', 'currency',
            'rights_duration_years', 'rights_conditions', 'land_use_permission',
            'notes',
        ]

    def validate_certificate_number(self, value):
        if LandCertificate.objects.filter(certificate_number=value).exists():
            raise serializers.ValidationError('Certificate number already exists.')
        return value


class OwnershipRecordSerializer(serializers.ModelSerializer):
    owner_name = serializers.SerializerMethodField()

    class Meta:
        model = OwnershipRecord
        fields = [
            'id', 'certificate', 'owner', 'owner_name',
            'ownership_type', 'acquisition_method', 'ownership_share',
            'acquisition_date', 'acquisition_price', 'currency',
            'is_current', 'valid_from', 'valid_to',
            'notarized_by', 'deed_number', 'deed_date',
            'blockchain_tx_hash', 'blockchain_network',
            'zkp_ownership_proof', 'notes', 'created_at',
        ]
        read_only_fields = ['id', 'is_current', 'blockchain_tx_hash', 'created_at']

    def get_owner_name(self, obj):
        return obj.owner.full_name if obj.owner_id else None


class OwnershipTransferCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnershipTransfer
        fields = [
            'certificate', 'new_owner', 'transfer_type',
            'transaction_amount', 'currency', 'notary',
            'bank_involved', 'notes',
        ]

    def validate(self, data):
        cert = data.get('certificate')
        if cert and cert.status not in ('active', 'encumbered'):
            raise serializers.ValidationError({'certificate': f'Certificate status "{cert.status}" does not allow transfer.'})
        if cert and cert.current_owner == data.get('new_owner'):
            raise serializers.ValidationError({'new_owner': 'New owner cannot be the same as current owner.'})
        return data


class OwnershipTransferSerializer(serializers.ModelSerializer):
    previous_owner_name = serializers.SerializerMethodField()
    new_owner_name = serializers.SerializerMethodField()
    certificate_number = serializers.SerializerMethodField()

    class Meta:
        model = OwnershipTransfer
        fields = [
            'id', 'transfer_reference', 'certificate', 'certificate_number',
            'previous_owner', 'previous_owner_name',
            'new_owner', 'new_owner_name',
            'transfer_type', 'status',
            'transaction_amount', 'currency',
            'bphtb_amount', 'pph_amount', 'notary_fee', 'total_cost',
            'notary', 'deed_number', 'deed_date',
            'bank_involved', 'bank', 'mortgage_released',
            'initiated_at', 'completed_at', 'deadline',
            'blockchain_tx_hash', 'blockchain_network',
            'cancellation_reason', 'notes', 'created_at',
        ]
        read_only_fields = [
            'id', 'transfer_reference', 'previous_owner', 'status',
            'bphtb_amount', 'pph_amount', 'total_cost',
            'blockchain_tx_hash', 'initiated_at', 'completed_at', 'created_at',
        ]

    def get_previous_owner_name(self, obj):
        return obj.previous_owner.full_name if obj.previous_owner_id else None

    def get_new_owner_name(self, obj):
        return obj.new_owner.full_name if obj.new_owner_id else None

    def get_certificate_number(self, obj):
        return obj.certificate.certificate_number if obj.certificate_id else None


class CertificateVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CertificateVerification
        fields = [
            'id', 'certificate', 'verification_type', 'result',
            'verified_by', 'verification_hash', 'details', 'errors',
            'is_automated', 'purpose', 'created_at',
        ]
        read_only_fields = ['id', 'result', 'verification_hash', 'is_automated', 'created_at']


class EncumbranceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Encumbrance
        fields = [
            'id', 'certificate', 'encumbrance_type', 'status',
            'encumbrance_number', 'beneficiary', 'beneficiary_name',
            'amount', 'currency', 'rank',
            'registered_date', 'effective_date', 'expiry_date', 'released_date',
            'notary', 'deed_number', 'terms', 'blockchain_tx_hash', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class LandValuationSerializer(serializers.ModelSerializer):
    class Meta:
        model = LandValuation
        fields = [
            'id', 'certificate', 'parcel', 'valuation_date', 'purpose',
            'market_value', 'assessed_value', 'njop_value', 'currency',
            'value_per_sqm', 'methodology',
            'appraiser_name', 'appraiser_license', 'appraiser_firm',
            'report_ipfs_cid', 'validity_months', 'is_certified',
            'market_conditions', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


# ─── SERVICES ────────────────────────────────────────────────────────────────

class CertificateService:
    @staticmethod
    def generate_transfer_reference() -> str:
        ts = int(timezone.now().timestamp() * 1000)
        rand = secrets.token_hex(4).upper()
        return f"TRF-{ts}-{rand}"

    @staticmethod
    def calculate_transfer_costs(transfer: OwnershipTransfer) -> dict:
        """Calculate BPHTB, PPh, notary fee."""
        amount = transfer.transaction_amount or 0
        cert = transfer.certificate
        njop = cert.njop_value or 0
        taxable_base = max(float(amount), float(njop)) - 60_000_000  # NPOP-TKPN 60 juta
        taxable_base = max(taxable_base, 0)
        bphtb = taxable_base * 0.05  # 5% BPHTB buyer
        pph = float(amount) * 0.025  # 2.5% PPh seller
        notary_fee = CertificateService._notary_fee_scale(float(amount))
        total = bphtb + pph + notary_fee
        return {
            'bphtb_amount': round(bphtb, 2),
            'pph_amount': round(pph, 2),
            'notary_fee': round(notary_fee, 2),
            'total_cost': round(total, 2),
        }

    @staticmethod
    def _notary_fee_scale(amount: float) -> float:
        """Indonesian notary fee scale (Permen Agraria)."""
        if amount <= 500_000_000:
            return amount * 0.01
        elif amount <= 1_000_000_000:
            return 5_000_000 + (amount - 500_000_000) * 0.0075
        else:
            return 8_750_000 + (amount - 1_000_000_000) * 0.005

    @staticmethod
    def compute_document_hash(content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()

    @staticmethod
    def verify_certificate_integrity(certificate: LandCertificate) -> dict:
        """Run full anti-forgery verification."""
        results = {
            'document_hash_valid': False,
            'pqc_signature_valid': False,
            'blockchain_confirmed': False,
            'ipfs_available': False,
            'overall': 'invalid',
            'errors': [],
        }
        try:
            from apps.accounts.services import PQCCryptographyService
            from apps.ipfs_storage.services import IPFSService
            from apps.blockchain.services import BlockchainService

            # 1. Check PQC signature
            if certificate.pqc_signature and certificate.pqc_signer_key_fingerprint:
                try:
                    from apps.accounts.models import PQCKeyPair
                    key = PQCKeyPair.objects.filter(
                        fingerprint=certificate.pqc_signer_key_fingerprint, is_active=True
                    ).first()
                    if key:
                        msg = f"{certificate.certificate_number}:{certificate.current_document_hash}".encode()
                        results['pqc_signature_valid'] = PQCCryptographyService.verify(
                            key.public_key, msg, certificate.pqc_signature, certificate.pqc_signature_algorithm
                        )
                except Exception as e:
                    results['errors'].append(f'PQC verify error: {e}')

            # 2. IPFS availability
            if certificate.ipfs_cid:
                try:
                    results['ipfs_available'] = IPFSService.check_availability(certificate.ipfs_cid)
                except Exception as e:
                    results['errors'].append(f'IPFS check error: {e}')

            # 3. Blockchain confirmation
            if certificate.blockchain_tx_hash:
                try:
                    results['blockchain_confirmed'] = BlockchainService.verify_transaction(
                        certificate.blockchain_network, certificate.blockchain_tx_hash
                    )
                except Exception as e:
                    results['errors'].append(f'Blockchain verify error: {e}')

            # 4. Document hash
            if certificate.original_document_hash and certificate.current_document_hash:
                results['document_hash_valid'] = certificate.original_document_hash == certificate.current_document_hash

            # Overall
            checks = [results['document_hash_valid'], results['pqc_signature_valid'], results['blockchain_confirmed']]
            if all(checks):
                results['overall'] = 'valid'
            elif any(checks):
                results['overall'] = 'inconclusive'
            else:
                results['overall'] = 'invalid'

        except Exception as e:
            results['errors'].append(str(e))
        return results


# ─── VIEWS ───────────────────────────────────────────────────────────────────

class LandParcelListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandParcelSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['status', 'province', 'regency', 'district']
    search_fields = ['parcel_id', 'address', 'bpn_reference']

    def get_queryset(self):
        return LandParcel.objects.select_related('province', 'regency', 'district', 'village').order_by('-created_at')


class LandParcelDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandParcelSerializer
    queryset = LandParcel.objects.all()


class LandCertificateListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandCertificateListSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['certificate_type', 'status', 'blockchain_network']
    search_fields = ['certificate_number', 'blockchain_tx_hash', 'nft_token_id']
    ordering_fields = ['created_at', 'registration_date', 'issue_date']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        qs = LandCertificate.objects.select_related('current_owner', 'parcel')
        if user.user_type == 'land_owner':
            qs = qs.filter(current_owner=user)
        elif user.user_type == 'notary':
            qs = qs.filter(issuing_notary=user)
        elif user.user_type in ('admin', 'bank', 'regulator'):
            pass  # Full access
        else:
            qs = qs.filter(current_owner=user)
        return qs


class LandCertificateCreateView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandCertificateCreateSerializer

    def create(self, request, *args, **kwargs):
        # Only notaries and admins can create
        if request.user.user_type not in ('notary', 'admin', 'property_dev'):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            cert = serializer.save(status='draft', created_by=request.user.id)

            # Create initial ownership record
            if cert.current_owner:
                OwnershipRecord.objects.create(
                    certificate=cert,
                    owner=cert.current_owner,
                    ownership_type='sole',
                    acquisition_method='first_registration',
                    ownership_share=1.0,
                    acquisition_date=cert.issue_date or timezone.now().date(),
                    is_current=True,
                    valid_from=cert.issue_date or timezone.now().date(),
                    notarized_by=cert.issuing_notary,
                )

        AuditService.log(
            user=request.user, action='create', resource_type='land_certificate',
            resource_id=str(cert.id), resource_label=cert.certificate_number,
            request=request, after_state={'status': cert.status},
        )
        return Response(LandCertificateDetailSerializer(cert).data, status=status.HTTP_201_CREATED)


class LandCertificateDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandCertificateDetailSerializer

    def get_queryset(self):
        user = self.request.user
        qs = LandCertificate.objects.select_related('parcel', 'current_owner', 'issuing_notary').prefetch_related('documents')
        if user.user_type == 'land_owner':
            return qs.filter(current_owner=user)
        return qs


class CertificateUploadDocumentView(APIView):
    """Upload & encrypt a certificate document to IPFS."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, certificate_id):
        try:
            cert = LandCertificate.objects.get(id=certificate_id)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Certificate not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Permission check
        if request.user.user_type not in ('notary', 'admin') and cert.current_owner != request.user:
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response({'detail': 'No file uploaded.'}, status=status.HTTP_400_BAD_REQUEST)

        document_type = request.data.get('document_type', 'supporting')
        document_name = request.data.get('document_name', file_obj.name)

        try:
            from apps.ipfs_storage.services import IPFSService
            from apps.accounts.services import PQCCryptographyService

            content = file_obj.read()
            sha256 = CertificateService.compute_document_hash(content)

            # Encrypt before upload
            enc_content, nonce = PQCCryptographyService.encrypt_for_storage(content)
            upload_bytes = f"{enc_content}:{nonce}".encode()

            # Upload to IPFS
            cid = IPFSService.upload(upload_bytes, file_name=f"{sha256}.enc")

            doc = CertificateDocument.objects.create(
                certificate=cert,
                document_type=document_type,
                document_name=document_name,
                ipfs_cid=cid,
                file_size_bytes=len(content),
                mime_type=file_obj.content_type or 'application/octet-stream',
                original_filename=file_obj.name,
                sha256_hash=sha256,
                encryption_algorithm='AES-256-GCM',
                uploaded_by=request.user,
                is_encrypted=True,
            )

            # Update certificate hash
            cert.current_document_hash = sha256
            if not cert.original_document_hash:
                cert.original_document_hash = sha256
            cert.save(update_fields=['current_document_hash', 'original_document_hash', 'updated_at'])

            AuditService.log(
                user=request.user, action='upload', resource_type='certificate_document',
                resource_id=str(doc.id), resource_label=document_name, request=request,
                after_state={'ipfs_cid': cid, 'sha256': sha256},
            )
            return Response(CertificateDocumentSerializer(doc).data, status=status.HTTP_201_CREATED)
        except Exception as e:
            logger.error(f"Document upload failed: {e}")
            return Response({'detail': f'Upload failed: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CertificateVerifyView(APIView):
    """Run full anti-forgery verification."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, certificate_id):
        try:
            cert = LandCertificate.objects.get(id=certificate_id)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        verification_type = request.data.get('verification_type', 'full')
        results = CertificateService.verify_certificate_integrity(cert)

        # Record verification
        cv = CertificateVerification.objects.create(
            certificate=cert,
            verification_type=verification_type,
            result=results['overall'],
            verified_by=request.user,
            details=results,
            errors=results.get('errors', []),
            is_automated=False,
            requester_ip=request.META.get('REMOTE_ADDR'),
            purpose=request.data.get('purpose', ''),
        )
        if results['overall'] == 'valid':
            cert.anti_forgery_verified = True
            cert.anti_forgery_verified_at = timezone.now()
            cert.save(update_fields=['anti_forgery_verified', 'anti_forgery_verified_at'])

        AuditService.log(
            user=request.user, action='verify', resource_type='land_certificate',
            resource_id=str(cert.id), resource_label=cert.certificate_number, request=request,
            after_state={'result': results['overall']},
        )
        return Response({'certificate_id': str(cert.id), 'result': results['overall'], 'details': results})


class OwnershipTransferInitiateView(APIView):
    """Initiate an ownership transfer."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = OwnershipTransferCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        cert = serializer.validated_data['certificate']
        if cert.current_owner != request.user and request.user.user_type not in ('notary', 'admin'):
            return Response({'detail': 'Only the current owner or notary can initiate a transfer.'}, status=status.HTTP_403_FORBIDDEN)

        with transaction.atomic():
            transfer = serializer.save(
                previous_owner=cert.current_owner,
                status='initiated',
                transfer_reference=CertificateService.generate_transfer_reference(),
            )
            # Calculate costs
            if transfer.transaction_amount:
                costs = CertificateService.calculate_transfer_costs(transfer)
                for field, val in costs.items():
                    setattr(transfer, field, val)
                transfer.save()

            # Create approval workflow
            approvals = [
                TransferApproval(transfer=transfer, approver_role='notary', approval_order=1),
                TransferApproval(transfer=transfer, approver_role='tax_office', approval_order=2),
                TransferApproval(transfer=transfer, approver_role='bpn', approval_order=3),
            ]
            if transfer.bank_involved:
                approvals.append(TransferApproval(transfer=transfer, approver_role='bank', approval_order=2))
            TransferApproval.objects.bulk_create(approvals)

        AuditService.log(
            user=request.user, action='create', resource_type='ownership_transfer',
            resource_id=str(transfer.id), resource_label=transfer.transfer_reference, request=request,
        )
        return Response(OwnershipTransferSerializer(transfer).data, status=status.HTTP_201_CREATED)


class OwnershipTransferDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = OwnershipTransferSerializer

    def get_queryset(self):
        user = self.request.user
        return OwnershipTransfer.objects.filter(
            models.Q(previous_owner=user) | models.Q(new_owner=user) |
            models.Q(notary=user)
        ) if user.user_type not in ('admin', 'bank') else OwnershipTransfer.objects.all()


class OwnershipTransferCompleteView(APIView):
    """Complete a transfer after all approvals."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, transfer_id):
        try:
            transfer = OwnershipTransfer.objects.select_for_update().get(id=transfer_id)
        except OwnershipTransfer.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        if request.user.user_type not in ('notary', 'admin'):
            return Response({'detail': 'Only notary or admin can complete a transfer.'}, status=status.HTTP_403_FORBIDDEN)

        pending_approvals = transfer.approvals.filter(status='pending').count()
        if pending_approvals > 0:
            return Response({'detail': f'{pending_approvals} approvals still pending.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Close old ownership record
            OwnershipRecord.objects.filter(certificate=transfer.certificate, is_current=True).update(
                is_current=False, valid_to=timezone.now().date()
            )
            # Create new ownership record
            new_rec = OwnershipRecord.objects.create(
                certificate=transfer.certificate,
                owner=transfer.new_owner,
                ownership_type='sole',
                acquisition_method=_transfer_type_to_method(transfer.transfer_type),
                ownership_share=1.0,
                acquisition_date=timezone.now().date(),
                acquisition_price=transfer.transaction_amount,
                is_current=True,
                valid_from=timezone.now().date(),
                notarized_by=transfer.notary,
                deed_number=transfer.deed_number,
                deed_date=transfer.deed_date,
            )
            # Update certificate
            cert = transfer.certificate
            cert.current_owner = transfer.new_owner
            cert.status = 'active'
            cert.save(update_fields=['current_owner', 'status', 'updated_at'])

            transfer.status = 'completed'
            transfer.completed_at = timezone.now()
            transfer.save(update_fields=['status', 'completed_at'])

            # Mint/transfer NFT async
            try:
                from apps.blockchain.services import BlockchainService
                BlockchainService.transfer_nft_async(transfer)
            except Exception as e:
                logger.error(f"NFT transfer async failed: {e}")

        AuditService.log(
            user=request.user, action='transfer', resource_type='land_certificate',
            resource_id=str(cert.id), resource_label=cert.certificate_number, request=request,
            after_state={'new_owner': str(transfer.new_owner.id), 'transfer_ref': transfer.transfer_reference},
        )
        return Response({'message': 'Transfer completed.', 'transfer': OwnershipTransferSerializer(transfer).data})


def _transfer_type_to_method(transfer_type: str) -> str:
    mapping = {
        'sale': 'purchase', 'inheritance': 'inheritance', 'gift': 'gift',
        'auction': 'auction', 'court_order': 'court_ruling', 'exchange': 'exchange',
    }
    return mapping.get(transfer_type, 'purchase')


class OwnershipHistoryView(APIView):
    """Full ownership chain for a certificate."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, certificate_id):
        try:
            cert = LandCertificate.objects.get(id=certificate_id)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        records = OwnershipRecord.objects.filter(certificate=cert).order_by('valid_from')
        return Response({
            'certificate_number': cert.certificate_number,
            'history': OwnershipRecordSerializer(records, many=True).data,
        })


class EncumbranceListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = EncumbranceSerializer

    def get_queryset(self):
        cert_id = self.request.query_params.get('certificate')
        qs = Encumbrance.objects.all()
        if cert_id:
            qs = qs.filter(certificate_id=cert_id)
        return qs


class LandValuationListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LandValuationSerializer

    def get_queryset(self):
        cert_id = self.request.query_params.get('certificate')
        qs = LandValuation.objects.all()
        if cert_id:
            qs = qs.filter(certificate_id=cert_id)
        return qs


# ─── URLS ────────────────────────────────────────────────────────────────────

import django.db.models as models

app_name = 'certificates'

urlpatterns = [
    # Administrative / Geographic
    path('provinces/', generics.ListAPIView.as_view(
        queryset=Province.objects.filter(is_active=True),
        serializer_class=ProvinceSerializer,
        permission_classes=[permissions.IsAuthenticated],
    ), name='province_list'),
    path('regencies/', generics.ListAPIView.as_view(
        queryset=Regency.objects.filter(is_active=True).select_related('province'),
        serializer_class=RegencySerializer,
        permission_classes=[permissions.IsAuthenticated],
    ), name='regency_list'),

    # Land Parcels
    path('parcels/', LandParcelListCreateView.as_view(), name='parcel_list'),
    path('parcels/<uuid:pk>/', LandParcelDetailView.as_view(), name='parcel_detail'),

    # Certificates
    path('', LandCertificateListView.as_view(), name='certificate_list'),
    path('create/', LandCertificateCreateView.as_view(), name='certificate_create'),
    path('<uuid:pk>/', LandCertificateDetailView.as_view(), name='certificate_detail'),
    path('<uuid:certificate_id>/upload/', CertificateUploadDocumentView.as_view(), name='certificate_upload'),
    path('<uuid:certificate_id>/verify/', CertificateVerifyView.as_view(), name='certificate_verify'),
    path('<uuid:certificate_id>/ownership-history/', OwnershipHistoryView.as_view(), name='ownership_history'),

    # Transfers
    path('transfers/initiate/', OwnershipTransferInitiateView.as_view(), name='transfer_initiate'),
    path('transfers/<uuid:pk>/', OwnershipTransferDetailView.as_view(), name='transfer_detail'),
    path('transfers/<uuid:transfer_id>/complete/', OwnershipTransferCompleteView.as_view(), name='transfer_complete'),

    # Encumbrances & Valuations
    path('encumbrances/', EncumbranceListView.as_view(), name='encumbrance_list'),
    path('valuations/', LandValuationListView.as_view(), name='valuation_list'),
]
