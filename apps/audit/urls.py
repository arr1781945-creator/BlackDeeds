from django.urls import path
from . import views

app_name = 'audit'

urlpatterns = [
    path('logs/', views.AuditLogListView.as_view(), name='audit_log_list'),
    path('logs/<uuid:pk>/', views.AuditLogDetailView.as_view(), name='audit_log_detail'),
    path('trail/<str:resource_type>/<str:resource_id>/', views.ResourceAuditTrailView.as_view(), name='resource_trail'),
]
