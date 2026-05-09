"""Audit Views"""
from rest_framework import generics, permissions, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import serializers
from django_filters.rest_framework import DjangoFilterBackend
from apps.blockchain.models import AuditLog, AuditLogArchive


class AuditLogSerializer(serializers.ModelSerializer):
    user_email = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            'id', 'user', 'user_email', 'action', 'resource_type', 'resource_id',
            'resource_label', 'ip_address', 'portal', 'endpoint', 'http_method',
            'response_status', 'duration_ms', 'is_sensitive', 'is_success',
            'error_message', 'correlation_id', 'blockchain_anchored',
            'blockchain_anchor_tx', 'ipfs_archived', 'ipfs_archive_cid', 'created_at',
        ]

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None


class AuditLogListView(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['action', 'resource_type', 'is_success', 'portal']
    search_fields = ['resource_id', 'resource_label', 'ip_address', 'correlation_id']
    ordering_fields = ['created_at', 'action']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        if user.is_staff or user.user_type == 'admin':
            return AuditLog.objects.all().select_related('user')
        # Users can only see their own audit logs
        return AuditLog.objects.filter(user=user).select_related('user')


class AuditLogDetailView(generics.RetrieveAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_staff or user.user_type == 'admin':
            return AuditLog.objects.all()
        return AuditLog.objects.filter(user=user)


class ResourceAuditTrailView(APIView):
    """Get full audit trail for a specific resource."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, resource_type, resource_id):
        logs = AuditLog.objects.filter(
            resource_type=resource_type,
            resource_id=str(resource_id),
        ).order_by('created_at')
        serializer = AuditLogSerializer(logs, many=True)
        return Response({'resource_type': resource_type, 'resource_id': resource_id, 'trail': serializer.data})
