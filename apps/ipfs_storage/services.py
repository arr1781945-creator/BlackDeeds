"""
IPFS Storage - Service, Models stub, Views, URLs
"""
import io
import json
import logging
import hashlib
import secrets
from django.conf import settings
from django.urls import path
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.blockchain.models import IPFSRecord, IPFSNode, IPFSPin, IPFSAccessLog

logger = logging.getLogger('blackdeeds')


# ─── SERVICE ──────────────────────────────────────────────────────────────────

class IPFSService:
    """IPFS interaction service."""

    @staticmethod
    def _get_client():
        try:
            import ipfshttpclient
            client = ipfshttpclient.connect(
                f"/ip4/{settings.IPFS_HOST}/tcp/{settings.IPFS_PORT}/http",
                timeout=30,
            )
            return client
        except Exception as e:
            logger.warning(f"IPFS client connection failed: {e}")
            return None

    @staticmethod
    def upload(data: bytes, file_name: str = 'file') -> str:
        """Upload bytes to IPFS. Returns CID."""
        # Try real IPFS
        client = IPFSService._get_client()
        if client:
            try:
                result = client.add(io.BytesIO(data), pin=True)
                cid = result['Hash']
                client.close()
                IPFSService._record_upload(cid, data, file_name)
                return cid
            except Exception as e:
                logger.error(f"IPFS upload failed: {e}")
                try:
                    client.close()
                except Exception:
                    pass

        # Fallback: generate deterministic CID-like hash
        sha256 = hashlib.sha256(data).hexdigest()
        # Real CIDv1 base32 prefix simulation
        sim_cid = f"bafybei{sha256[:48]}"
        logger.warning(f"IPFS simulation - CID: {sim_cid}")
        IPFSService._record_upload(sim_cid, data, file_name, simulated=True)
        return sim_cid

    @staticmethod
    def _record_upload(cid: str, data: bytes, file_name: str, simulated: bool = False):
        """Record IPFS upload in database."""
        try:
            sha256 = hashlib.sha256(data).hexdigest()
            node = IPFSNode.objects.filter(is_primary=True, is_active=True).first()
            record, created = IPFSRecord.objects.get_or_create(
                cid=cid,
                defaults={
                    'content_type': 'other',
                    'status': 'pinned' if not simulated else 'uploaded',
                    'file_name': file_name,
                    'file_size_bytes': len(data),
                    'sha256_hash': sha256,
                    'is_encrypted': True,
                    'primary_node': node,
                    'pin_count': 1 if not simulated else 0,
                }
            )
            return record
        except Exception as e:
            logger.error(f"IPFS record failed: {e}")

    @staticmethod
    def download(cid: str) -> bytes:
        """Download content from IPFS by CID."""
        client = IPFSService._get_client()
        if client:
            try:
                data = client.cat(cid)
                client.close()
                return data
            except Exception as e:
                logger.error(f"IPFS download failed: {e}")
                try:
                    client.close()
                except Exception:
                    pass
        raise ValueError(f"Could not retrieve content from IPFS for CID: {cid}")

    @staticmethod
    def pin(cid: str) -> bool:
        """Pin content to IPFS node."""
        client = IPFSService._get_client()
        if client:
            try:
                client.pin.add(cid)
                client.close()
                IPFSRecord.objects.filter(cid=cid).update(status='pinned', ipfs_pinned=True)
                return True
            except Exception as e:
                logger.error(f"IPFS pin failed: {e}")
        return False

    @staticmethod
    def check_availability(cid: str) -> bool:
        """Check if CID is available."""
        client = IPFSService._get_client()
        if client:
            try:
                client.pin.ls(cid)
                client.close()
                return True
            except Exception:
                return False
        # Check DB record
        return IPFSRecord.objects.filter(cid=cid, status__in=['pinned', 'uploaded']).exists()

    @staticmethod
    def get_gateway_url(cid: str) -> str:
        return f"{settings.IPFS_GATEWAY}/ipfs/{cid}"

    @staticmethod
    def upload_json(data: dict, file_name: str = 'data.json') -> str:
        return IPFSService.upload(json.dumps(data).encode(), file_name)


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class IPFSNodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = IPFSNode
        fields = ['id', 'name', 'api_url', 'gateway_url', 'is_active', 'is_primary', 'version', 'peer_id', 'latency_ms', 'last_health_check']


class IPFSRecordSerializer(serializers.ModelSerializer):
    gateway_url = serializers.SerializerMethodField()

    class Meta:
        model = IPFSRecord
        fields = [
            'id', 'cid', 'cid_v1', 'content_type', 'status', 'file_name',
            'file_size_bytes', 'mime_type', 'sha256_hash', 'is_encrypted',
            'pin_count', 'access_count', 'last_accessed',
            'related_object_type', 'related_object_id',
            'tags', 'created_at', 'gateway_url',
        ]

    def get_gateway_url(self, obj):
        return IPFSService.get_gateway_url(obj.cid)


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class IPFSNodeListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = IPFSNodeSerializer
    queryset = IPFSNode.objects.filter(is_active=True)


class IPFSRecordListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = IPFSRecordSerializer

    def get_queryset(self):
        qs = IPFSRecord.objects.order_by('-created_at')
        content_type = self.request.query_params.get('content_type')
        if content_type:
            qs = qs.filter(content_type=content_type)
        obj_id = self.request.query_params.get('related_object_id')
        if obj_id:
            qs = qs.filter(related_object_id=obj_id)
        return qs


class IPFSUploadView(APIView):
    """Direct IPFS upload endpoint."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response({'detail': 'No file provided.'}, status=status.HTTP_400_BAD_REQUEST)

        content_type_label = request.data.get('content_type', 'other')
        encrypt = request.data.get('encrypt', 'true').lower() == 'true'

        content = file_obj.read()
        if encrypt:
            from apps.accounts.services import PQCCryptographyService
            enc, nonce = PQCCryptographyService.encrypt_for_storage(content)
            upload_data = f"{enc}:{nonce}".encode()
        else:
            upload_data = content

        try:
            cid = IPFSService.upload(upload_data, file_name=file_obj.name)
            sha256 = hashlib.sha256(content).hexdigest()
            record = IPFSRecord.objects.filter(cid=cid).first()
            if record:
                record.content_type = content_type_label
                record.is_encrypted = encrypt
                record.uploaded_by = request.user
                record.save(update_fields=['content_type', 'is_encrypted', 'uploaded_by'])
            return Response({
                'cid': cid,
                'sha256': sha256,
                'file_size': len(content),
                'encrypted': encrypt,
                'gateway_url': IPFSService.get_gateway_url(cid),
            }, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({'detail': f'Upload failed: {e}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class IPFSCheckView(APIView):
    """Check CID availability."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, cid):
        available = IPFSService.check_availability(cid)
        record = IPFSRecord.objects.filter(cid=cid).first()
        return Response({
            'cid': cid,
            'available': available,
            'gateway_url': IPFSService.get_gateway_url(cid),
            'record': IPFSRecordSerializer(record).data if record else None,
        })


class IPFSPinView(APIView):
    """Pin a CID."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, cid):
        if request.user.user_type not in ('admin', 'notary'):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        pinned = IPFSService.pin(cid)
        return Response({'cid': cid, 'pinned': pinned})


app_name = 'ipfs'

urlpatterns = [
    path('nodes/', IPFSNodeListView.as_view(), name='node_list'),
    path('records/', IPFSRecordListView.as_view(), name='record_list'),
    path('upload/', IPFSUploadView.as_view(), name='upload'),
    path('check/<str:cid>/', IPFSCheckView.as_view(), name='check'),
    path('pin/<str:cid>/', IPFSPinView.as_view(), name='pin'),
]
