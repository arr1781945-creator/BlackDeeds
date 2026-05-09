"""
Property Developer Portal - Views & URLs
Project management, unit sales, certificate minting for subdivisions
"""
import logging
from django.urls import path
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, filters
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from apps.blockchain.models import DeveloperProfile, PropertyProject, PropertyUnit
from apps.certificates.models import LandCertificate
from apps.audit.services import AuditService

logger = logging.getLogger('blackdeeds')


def _require_developer(user):
    return user.user_type in ('property_dev', 'admin')


# ─── SERIALIZERS ──────────────────────────────────────────────────────────────

class DeveloperProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeveloperProfile
        fields = [
            'id', 'user', 'company_name', 'npwp', 'siup_number',
            'tdp_number', 'nib_company', 'rei_membership', 'status',
            'establishment_date', 'director_name', 'website',
            'business_address', 'credit_rating',
            'total_projects', 'active_projects', 'created_at',
        ]
        read_only_fields = ['id', 'total_projects', 'active_projects', 'created_at']


class PropertyProjectSerializer(serializers.ModelSerializer):
    developer_name = serializers.SerializerMethodField()
    province_name = serializers.SerializerMethodField()

    class Meta:
        model = PropertyProject
        fields = [
            'id', 'developer', 'developer_name',
            'project_name', 'project_code', 'project_type', 'status',
            'province', 'province_name', 'regency', 'district', 'address',
            'total_land_area_sqm', 'total_units', 'available_units', 'sold_units',
            'price_range_min', 'price_range_max', 'currency',
            'imb_number', 'pbg_number', 'site_plan_ipfs_cid',
            'master_certificate', 'start_date', 'completion_date', 'handover_date',
            'escrow_bank', 'marketing_ipfs_cids', 'created_at',
        ]
        read_only_fields = ['id', 'sold_units', 'created_at']

    def get_developer_name(self, obj):
        return obj.developer.company_name if obj.developer_id else None

    def get_province_name(self, obj):
        return obj.province.name if obj.province_id else None


class PropertyUnitSerializer(serializers.ModelSerializer):
    project_name = serializers.SerializerMethodField()
    buyer_name = serializers.SerializerMethodField()

    class Meta:
        model = PropertyUnit
        fields = [
            'id', 'project', 'project_name', 'unit_number', 'block', 'floor',
            'unit_type', 'land_area_sqm', 'building_area_sqm', 'price',
            'status', 'certificate', 'buyer', 'buyer_name',
            'reservation_date', 'sale_date', 'handover_date',
            'specifications', 'floor_plan_ipfs_cid', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def get_project_name(self, obj):
        return obj.project.project_name if obj.project_id else None

    def get_buyer_name(self, obj):
        return obj.buyer.full_name if obj.buyer_id else None


# ─── VIEWS ────────────────────────────────────────────────────────────────────

class DeveloperProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DeveloperProfileSerializer

    def get_object(self):
        if not _require_developer(self.request.user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Developer access only.')
        try:
            return self.request.user.developer_profile
        except DeveloperProfile.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound('Developer profile not found.')


class ProjectListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PropertyProjectSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'project_type', 'province']
    search_fields = ['project_name', 'project_code', 'address']
    ordering_fields = ['created_at', 'start_date']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        if user.user_type == 'admin':
            return PropertyProject.objects.select_related('developer', 'province').all()
        if not _require_developer(user):
            return PropertyProject.objects.filter(status='completed')  # Public can see completed
        try:
            return PropertyProject.objects.filter(developer=user.developer_profile).select_related('province')
        except DeveloperProfile.DoesNotExist:
            return PropertyProject.objects.none()

    def create(self, request, *args, **kwargs):
        if not _require_developer(request.user):
            return Response({'detail': 'Developer access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            dev_profile = request.user.developer_profile
        except DeveloperProfile.DoesNotExist:
            return Response({'detail': 'Developer profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        project = serializer.save(developer=dev_profile)
        dev_profile.total_projects += 1
        dev_profile.active_projects += 1
        dev_profile.save(update_fields=['total_projects', 'active_projects'])
        AuditService.log(user=request.user, action='create', resource_type='property_project', resource_id=str(project.id), resource_label=project.project_name, request=request)
        return Response(PropertyProjectSerializer(project).data, status=status.HTTP_201_CREATED)


class ProjectDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PropertyProjectSerializer

    def get_queryset(self):
        user = self.request.user
        if user.user_type == 'admin':
            return PropertyProject.objects.all()
        try:
            return PropertyProject.objects.filter(developer=user.developer_profile)
        except DeveloperProfile.DoesNotExist:
            return PropertyProject.objects.none()


class UnitListView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PropertyUnitSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['status', 'project', 'unit_type']
    search_fields = ['unit_number', 'block']

    def get_queryset(self):
        user = self.request.user
        project_id = self.request.query_params.get('project')
        qs = PropertyUnit.objects.select_related('project', 'buyer', 'certificate')
        if project_id:
            qs = qs.filter(project_id=project_id)
        if not _require_developer(user) and user.user_type != 'admin':
            qs = qs.filter(status='available')
        return qs

    def create(self, request, *args, **kwargs):
        if not _require_developer(request.user):
            return Response({'detail': 'Developer access only.'}, status=status.HTTP_403_FORBIDDEN)
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        unit = serializer.save()
        # Update available_units counter
        project = unit.project
        project.total_units += 1
        project.available_units += 1
        project.save(update_fields=['total_units', 'available_units'])
        return Response(PropertyUnitSerializer(unit).data, status=status.HTTP_201_CREATED)


class UnitReserveView(APIView):
    """Reserve a unit for a buyer."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, unit_id):
        if not _require_developer(request.user):
            return Response({'detail': 'Developer access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            unit = PropertyUnit.objects.get(id=unit_id, status='available')
        except PropertyUnit.DoesNotExist:
            return Response({'detail': 'Unit not found or not available.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.accounts.models import User as UserModel
        buyer_id = request.data.get('buyer_id')
        try:
            buyer = UserModel.objects.get(id=buyer_id)
        except UserModel.DoesNotExist:
            return Response({'detail': 'Buyer not found.'}, status=status.HTTP_404_NOT_FOUND)

        unit.status = 'reserved'
        unit.buyer = buyer
        unit.reservation_date = timezone.now().date()
        unit.save(update_fields=['status', 'buyer', 'reservation_date'])

        project = unit.project
        project.available_units = max(0, project.available_units - 1)
        project.save(update_fields=['available_units'])

        AuditService.log(user=request.user, action='update', resource_type='property_unit', resource_id=str(unit.id), request=request, after_state={'status': 'reserved', 'buyer': str(buyer.id)})
        return Response(PropertyUnitSerializer(unit).data)


class UnitSellView(APIView):
    """Mark unit as sold and link certificate."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, unit_id):
        if not _require_developer(request.user):
            return Response({'detail': 'Developer access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            unit = PropertyUnit.objects.get(id=unit_id, status__in=['available', 'reserved'])
        except PropertyUnit.DoesNotExist:
            return Response({'detail': 'Unit not found or already sold.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.accounts.models import User as UserModel
        buyer_id = request.data.get('buyer_id', str(unit.buyer_id) if unit.buyer_id else None)
        certificate_id = request.data.get('certificate_id')

        if buyer_id:
            try:
                unit.buyer = UserModel.objects.get(id=buyer_id)
            except UserModel.DoesNotExist:
                return Response({'detail': 'Buyer not found.'}, status=status.HTTP_404_NOT_FOUND)

        if certificate_id:
            try:
                cert = LandCertificate.objects.get(id=certificate_id)
                unit.certificate = cert
            except LandCertificate.DoesNotExist:
                return Response({'detail': 'Certificate not found.'}, status=status.HTTP_404_NOT_FOUND)

        was_reserved = unit.status == 'reserved'
        unit.status = 'sold'
        unit.sale_date = timezone.now().date()
        unit.save(update_fields=['status', 'buyer', 'certificate', 'sale_date'])

        project = unit.project
        if not was_reserved:
            project.available_units = max(0, project.available_units - 1)
        project.sold_units += 1
        project.save(update_fields=['available_units', 'sold_units'])

        AuditService.log(user=request.user, action='update', resource_type='property_unit', resource_id=str(unit.id), request=request, after_state={'status': 'sold'})
        return Response(PropertyUnitSerializer(unit).data)


class MintProjectCertificatesView(APIView):
    """Batch mint NFTs for all units with certificates."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, project_id):
        if not _require_developer(request.user):
            return Response({'detail': 'Developer access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            project = PropertyProject.objects.get(id=project_id)
        except PropertyProject.DoesNotExist:
            return Response({'detail': 'Project not found.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.blockchain.services import BlockchainService
        units_with_certs = PropertyUnit.objects.filter(project=project, certificate__isnull=False, certificate__nft_token_id='')
        minted = []
        errors = []
        for unit in units_with_certs:
            try:
                result = BlockchainService.mint_certificate_nft(unit.certificate)
                unit.certificate.nft_token_id = result['token_id']
                unit.certificate.blockchain_tx_hash = result['tx_hash']
                unit.certificate.save(update_fields=['nft_token_id', 'blockchain_tx_hash'])
                minted.append({'unit_number': unit.unit_number, 'token_id': result['token_id']})
            except Exception as e:
                errors.append({'unit_number': unit.unit_number, 'error': str(e)})

        return Response({'project': project.project_name, 'minted': len(minted), 'errors': len(errors), 'details': minted, 'error_details': errors})


class DeveloperDashboardView(APIView):
    """Developer portal dashboard."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not _require_developer(request.user):
            return Response({'detail': 'Developer access only.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            profile = request.user.developer_profile
        except DeveloperProfile.DoesNotExist:
            return Response({'detail': 'Profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        projects = PropertyProject.objects.filter(developer=profile)
        units = PropertyUnit.objects.filter(project__developer=profile)

        return Response({
            'company': profile.company_name,
            'stats': {
                'total_projects': projects.count(),
                'active_projects': projects.filter(status__in=['under_construction', 'approved']).count(),
                'total_units': units.count(),
                'available_units': units.filter(status='available').count(),
                'reserved_units': units.filter(status='reserved').count(),
                'sold_units': units.filter(status='sold').count(),
                'total_revenue': sum(float(u.price) for u in units.filter(status='sold')),
                'certificates_minted': units.filter(certificate__nft_token_id__isnull=False).exclude(certificate__nft_token_id='').count(),
            },
            'recent_projects': PropertyProjectSerializer(projects.order_by('-created_at')[:5], many=True).data,
        })


app_name = 'property_dev'

urlpatterns = [
    path('dashboard/', DeveloperDashboardView.as_view(), name='dashboard'),
    path('profile/', DeveloperProfileView.as_view(), name='profile'),
    path('projects/', ProjectListView.as_view(), name='project_list'),
    path('projects/<uuid:pk>/', ProjectDetailView.as_view(), name='project_detail'),
    path('projects/<uuid:project_id>/mint-certificates/', MintProjectCertificatesView.as_view(), name='mint_project_certs'),
    path('units/', UnitListView.as_view(), name='unit_list'),
    path('units/<uuid:unit_id>/reserve/', UnitReserveView.as_view(), name='unit_reserve'),
    path('units/<uuid:unit_id>/sell/', UnitSellView.as_view(), name='unit_sell'),
]
