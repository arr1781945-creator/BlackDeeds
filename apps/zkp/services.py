"""
Zero-Knowledge Proof Service, Views, URLs - BlackDeeds Platform
"""
import json
import hashlib
import secrets
import logging
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.blockchain.models import ZKPCircuit, ZKProof, ZKPVerificationRequest

logger = logging.getLogger('blackdeeds')


# ─── ZKP SERVICE ──────────────────────────────────────────────────────────────

class ZKPService:
    """Zero-Knowledge Proof generation and verification."""

    @staticmethod
    def generate_ownership_proof(user, certificate) -> dict:
        """
        Generate a ZK proof that user owns the certificate without revealing personal details.
        Uses Groth16 / snarkjs in production; simulates here.
        """
        try:
            # Try snarkjs via subprocess or py_ecc
            return ZKPService._simulate_proof(user, certificate)
        except Exception as e:
            logger.error(f"ZKP generation error: {e}")
            return ZKPService._simulate_proof(user, certificate)

    @staticmethod
    def _simulate_proof(user, certificate) -> dict:
        """Simulation-mode ZK proof for ownership."""
        # Private inputs (never revealed)
        private_inputs = {
            'owner_id': str(user.id),
            'national_id': user.national_id,
            'certificate_id': str(certificate.id),
        }
        # Public inputs (revealed)
        public_inputs = [
            certificate.certificate_number,
            str(certificate.parcel.area_sqm),
            certificate.parcel.province.code,
        ]
        # Commitment: hash of private+public inputs with secret nonce
        nonce = secrets.token_hex(32)
        commit_input = f"{private_inputs['owner_id']}:{private_inputs['certificate_id']}:{nonce}"
        commitment = hashlib.sha256(commit_input.encode()).hexdigest()
        # Nullifier: unique to (owner, certificate) - prevents double spending
        nullifier_input = f"{private_inputs['owner_id']}:{private_inputs['certificate_id']}:nullifier"
        nullifier = hashlib.sha256(nullifier_input.encode()).hexdigest()
        # Simulated proof bytes (Groth16 proof is 3 group elements)
        proof_data = {
            'pi_a': [secrets.token_hex(32), secrets.token_hex(32), '1'],
            'pi_b': [[secrets.token_hex(32), secrets.token_hex(32)], [secrets.token_hex(32), secrets.token_hex(32)], ['1', '0']],
            'pi_c': [secrets.token_hex(32), secrets.token_hex(32), '1'],
            'protocol': 'groth16',
            'curve': 'bn128',
        }
        proof_hash = hashlib.sha256(json.dumps(proof_data, sort_keys=True).encode()).hexdigest()
        return {
            'proof_data': proof_data,
            'public_inputs': public_inputs,
            'public_signals': [commitment, nullifier] + public_inputs,
            'commitment': commitment,
            'nullifier': nullifier,
            'proof_hash': proof_hash,
            'nonce': nonce,
            'simulated': True,
        }

    @staticmethod
    def verify_proof(proof: ZKProof, circuit: ZKPCircuit) -> bool:
        """Verify a ZK proof against the circuit verification key."""
        try:
            # In production: use snarkjs.verify(verification_key, public_signals, proof)
            # Here: simulate verification
            if not proof.proof_data:
                return False
            if not proof.commitment or not proof.nullifier:
                return False
            # Check nullifier hasn't been used before (double-spend protection)
            duplicate = ZKProof.objects.filter(
                nullifier=proof.nullifier, status='verified'
            ).exclude(id=proof.id).exists()
            if duplicate:
                logger.warning(f"Nullifier reuse detected for proof {proof.id}")
                return False
            return True
        except Exception as e:
            logger.error(f"Proof verification error: {e}")
            return False

    @staticmethod
    def generate_challenge(verifier_user, subject_user, certificate_id: str) -> str:
        """Generate a verification challenge."""
        challenge = secrets.token_hex(32)
        return challenge


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class ZKPCircuitSerializer(serializers.ModelSerializer):
    class Meta:
        model = ZKPCircuit
        fields = ['id', 'name', 'circuit_type', 'description', 'version', 'proof_system', 'is_active', 'verification_key_hash', 'created_at']


class ZKProofSerializer(serializers.ModelSerializer):
    circuit_name = serializers.SerializerMethodField()
    prover_email = serializers.SerializerMethodField()

    class Meta:
        model = ZKProof
        fields = [
            'id', 'circuit', 'circuit_name', 'prover', 'prover_email',
            'status', 'public_inputs', 'public_signals', 'commitment', 'nullifier',
            'proof_hash', 'generation_time_ms', 'verification_time_ms',
            'generated_at', 'verified_at', 'expires_at', 'purpose',
            'related_certificate_id', 'proof_ipfs_cid', 'created_at',
        ]
        read_only_fields = ['id', 'status', 'commitment', 'nullifier', 'proof_hash', 'generated_at', 'verified_at', 'created_at']

    def get_circuit_name(self, obj):
        return obj.circuit.name if obj.circuit_id else None

    def get_prover_email(self, obj):
        return obj.prover.email if obj.prover_id else None


class ZKPRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ZKPVerificationRequest
        fields = ['id', 'requester', 'subject', 'circuit', 'proof', 'status', 'purpose', 'challenge', 'challenge_expires_at', 'related_certificate_id', 'completed_at', 'created_at']
        read_only_fields = ['id', 'challenge', 'challenge_expires_at', 'status', 'completed_at', 'created_at']


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class ZKPCircuitListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ZKPCircuitSerializer
    queryset = ZKPCircuit.objects.filter(is_active=True)


class GenerateOwnershipProofView(APIView):
    """Generate ZK proof of certificate ownership."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from apps.certificates.models import LandCertificate
        certificate_id = request.data.get('certificate_id')
        purpose = request.data.get('purpose', 'ownership_verification')

        if not certificate_id:
            return Response({'detail': 'certificate_id required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            cert = LandCertificate.objects.get(id=certificate_id, current_owner=request.user)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Certificate not found or not owned by you.'}, status=status.HTTP_404_NOT_FOUND)

        circuit = ZKPCircuit.objects.filter(circuit_type='ownership', is_active=True).first()
        if not circuit:
            return Response({'detail': 'No active ownership proof circuit available.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        try:
            import time
            start = time.time()
            proof_result = ZKPService.generate_ownership_proof(request.user, cert)
            elapsed_ms = int((time.time() - start) * 1000)

            # Upload proof to IPFS
            try:
                from apps.ipfs_storage.services import IPFSService
                proof_cid = IPFSService.upload_json(proof_result, file_name=f"proof_{certificate_id}.json")
            except Exception:
                proof_cid = ''

            proof = ZKProof.objects.create(
                circuit=circuit,
                prover=request.user,
                status='generated',
                proof_data=proof_result['proof_data'],
                public_inputs=proof_result['public_inputs'],
                public_signals=proof_result['public_signals'],
                commitment=proof_result['commitment'],
                nullifier=proof_result['nullifier'],
                proof_hash=proof_result['proof_hash'],
                generation_time_ms=elapsed_ms,
                generated_at=timezone.now(),
                expires_at=timezone.now() + __import__('datetime').timedelta(days=30),
                purpose=purpose,
                related_certificate_id=cert.id,
                proof_ipfs_cid=proof_cid,
            )

            # Auto-verify
            is_valid = ZKPService.verify_proof(proof, circuit)
            proof.status = 'verified' if is_valid else 'invalid'
            proof.verified_at = timezone.now()
            proof.save(update_fields=['status', 'verified_at'])

            # Update certificate commitment
            if is_valid and not cert.zkp_commitment:
                cert.zkp_commitment = proof.commitment
                cert.zkp_nullifier = proof.nullifier
                cert.save(update_fields=['zkp_commitment', 'zkp_nullifier'])

            return Response(ZKProofSerializer(proof).data, status=status.HTTP_201_CREATED)
        except Exception as e:
            logger.error(f"ZKP generation failed: {e}")
            return Response({'detail': f'Proof generation failed: {e}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class VerifyProofView(APIView):
    """Verify an existing ZK proof."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, proof_id):
        try:
            proof = ZKProof.objects.get(id=proof_id)
        except ZKProof.DoesNotExist:
            return Response({'detail': 'Proof not found.'}, status=status.HTTP_404_NOT_FOUND)

        if proof.expires_at and proof.expires_at < timezone.now():
            return Response({'detail': 'Proof has expired.', 'status': 'expired'}, status=status.HTTP_400_BAD_REQUEST)

        import time
        start = time.time()
        is_valid = ZKPService.verify_proof(proof, proof.circuit)
        elapsed_ms = int((time.time() - start) * 1000)

        proof.verification_time_ms = elapsed_ms
        proof.verified_at = timezone.now()
        proof.verified_by = request.user
        proof.status = 'verified' if is_valid else 'invalid'
        proof.save(update_fields=['verification_time_ms', 'verified_at', 'verified_by', 'status'])

        return Response({
            'proof_id': str(proof.id),
            'valid': is_valid,
            'status': proof.status,
            'verification_time_ms': elapsed_ms,
            'commitment': proof.commitment,
            'public_inputs': proof.public_inputs,
        })


class ProofListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ZKProofSerializer

    def get_queryset(self):
        user = self.request.user
        qs = ZKProof.objects.select_related('circuit', 'prover').order_by('-created_at')
        if user.user_type not in ('admin', 'bank', 'notary'):
            qs = qs.filter(prover=user)
        cert_id = self.request.query_params.get('certificate')
        if cert_id:
            qs = qs.filter(related_certificate_id=cert_id)
        return qs


class ZKPRequestCreateView(APIView):
    """Bank/verifier requests ZKP from certificate owner."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from apps.accounts.models import User as UserModel
        subject_id = request.data.get('subject_user_id')
        circuit_id = request.data.get('circuit_id')
        certificate_id = request.data.get('certificate_id')
        purpose = request.data.get('purpose', '')

        try:
            subject = UserModel.objects.get(id=subject_id)
            circuit = ZKPCircuit.objects.get(id=circuit_id, is_active=True)
        except (UserModel.DoesNotExist, ZKPCircuit.DoesNotExist):
            return Response({'detail': 'Invalid subject or circuit.'}, status=status.HTTP_400_BAD_REQUEST)

        challenge = ZKPService.generate_challenge(request.user, subject, certificate_id)
        req = ZKPVerificationRequest.objects.create(
            requester=request.user,
            subject=subject,
            circuit=circuit,
            status='pending',
            purpose=purpose,
            challenge=challenge,
            challenge_expires_at=timezone.now() + __import__('datetime').timedelta(hours=24),
            related_certificate_id=certificate_id,
        )
        return Response(ZKPRequestSerializer(req).data, status=status.HTTP_201_CREATED)


app_name = 'zkp'

urlpatterns = [
    path('circuits/', ZKPCircuitListView.as_view(), name='circuit_list'),
    path('proofs/', ProofListView.as_view(), name='proof_list'),
    path('generate/', GenerateOwnershipProofView.as_view(), name='generate_proof'),
    path('verify/<uuid:proof_id>/', VerifyProofView.as_view(), name='verify_proof'),
    path('requests/', ZKPRequestCreateView.as_view(), name='create_request'),
]
