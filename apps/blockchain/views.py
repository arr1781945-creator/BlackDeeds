"""Blockchain Views & URLs"""
import logging
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.urls import path
from .models import BlockchainNetwork, BlockchainTransaction, NFTToken, SmartContract, BlockchainWallet
from .services import BlockchainService
from apps.audit.services import AuditService
from apps.certificates.models import LandCertificate

logger = logging.getLogger('blackdeeds')


class BlockchainNetworkSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockchainNetwork
        fields = ['id', 'name', 'display_name', 'chain_id', 'network_type', 'consensus', 'rpc_url', 'explorer_url', 'native_currency', 'is_active', 'is_default', 'block_time_seconds', 'confirmations_required', 'health_status', 'last_checked_at']


class BlockchainTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockchainTransaction
        fields = ['id', 'network', 'tx_type', 'status', 'tx_hash', 'from_address', 'to_address', 'gas_used', 'block_number', 'confirmations', 'function_name', 'revert_reason', 'submitted_at', 'confirmed_at', 'related_certificate_id', 'created_at']


class NFTTokenSerializer(serializers.ModelSerializer):
    class Meta:
        model = NFTToken
        fields = ['id', 'network', 'contract', 'token_id', 'token_uri', 'metadata_ipfs_cid', 'metadata', 'current_owner_address', 'status', 'minted_at', 'certificate_id']


class SmartContractSerializer(serializers.ModelSerializer):
    class Meta:
        model = SmartContract
        fields = ['id', 'network', 'contract_type', 'name', 'address', 'deployed_at', 'version', 'is_active', 'is_upgradeable', 'verified_on_explorer']


# ─── Views ─────────────────────────────────────────────────────────────────

class NetworkListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = BlockchainNetworkSerializer
    queryset = BlockchainNetwork.objects.filter(is_active=True)


class NetworkStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, network_name):
        result = BlockchainService.get_network_status(network_name)
        return Response(result)


class TransactionListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = BlockchainTransactionSerializer

    def get_queryset(self):
        user = self.request.user
        qs = BlockchainTransaction.objects.select_related('network').order_by('-created_at')
        if user.user_type not in ('admin', 'regulator'):
            qs = qs.filter(initiated_by=user)
        cert_id = self.request.query_params.get('certificate')
        if cert_id:
            qs = qs.filter(related_certificate_id=cert_id)
        return qs


class TransactionDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = BlockchainTransactionSerializer
    queryset = BlockchainTransaction.objects.all()


class MintCertificateView(APIView):
    """Mint a land certificate as NFT."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, certificate_id):
        if request.user.user_type not in ('notary', 'admin', 'property_dev'):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            cert = LandCertificate.objects.get(id=certificate_id)
        except LandCertificate.DoesNotExist:
            return Response({'detail': 'Certificate not found.'}, status=status.HTTP_404_NOT_FOUND)
        if cert.nft_token_id:
            return Response({'detail': 'Certificate already minted.', 'token_id': cert.nft_token_id}, status=status.HTTP_400_BAD_REQUEST)
        if not cert.ipfs_cid:
            return Response({'detail': 'Certificate must be uploaded to IPFS before minting.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            network_name = request.data.get('network', 'custom')
            result = BlockchainService.mint_certificate_nft(cert)
            cert.nft_token_id = result['token_id']
            cert.blockchain_tx_hash = result['tx_hash']
            cert.blockchain_network = result['network']
            cert.blockchain_minted_at = __import__('django.utils.timezone', fromlist=['now']).now()
            cert.save(update_fields=['nft_token_id', 'blockchain_tx_hash', 'blockchain_network', 'blockchain_minted_at', 'updated_at'])
            AuditService.log(user=request.user, action='mint', resource_type='land_certificate', resource_id=str(cert.id), resource_label=cert.certificate_number, request=request, after_state=result)
            return Response({'message': 'Certificate minted successfully.', **result})
        except Exception as e:
            logger.error(f"Mint failed: {e}")
            return Response({'detail': f'Minting failed: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class NFTListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NFTTokenSerializer

    def get_queryset(self):
        return NFTToken.objects.select_related('network', 'contract').order_by('-minted_at')


class SmartContractListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SmartContractSerializer
    queryset = SmartContract.objects.filter(is_active=True).select_related('network')


app_name = 'blockchain'

urlpatterns = [
    path('networks/', NetworkListView.as_view(), name='network_list'),
    path('networks/<str:network_name>/status/', NetworkStatusView.as_view(), name='network_status'),
    path('transactions/', TransactionListView.as_view(), name='tx_list'),
    path('transactions/<uuid:pk>/', TransactionDetailView.as_view(), name='tx_detail'),
    path('mint/<uuid:certificate_id>/', MintCertificateView.as_view(), name='mint_certificate'),
    path('nfts/', NFTListView.as_view(), name='nft_list'),
    path('contracts/', SmartContractListView.as_view(), name='contract_list'),
]
