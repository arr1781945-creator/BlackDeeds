"""Accounts URLs"""
from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from . import views

app_name = 'accounts'

urlpatterns = [
    # Auth
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),

    # Email & Password
    path('email-verify/', views.EmailVerifyView.as_view(), name='email_verify'),
    path('password-change/', views.PasswordChangeView.as_view(), name='password_change'),
    path('password-reset/', views.PasswordResetRequestView.as_view(), name='password_reset'),
    path('password-reset/confirm/', views.PasswordResetConfirmView.as_view(), name='password_reset_confirm'),

    # Profile
    path('profile/', views.UserProfileView.as_view(), name='profile'),
    path('users/', views.UserListView.as_view(), name='user_list'),

    # MFA
    path('mfa/devices/', views.MFADeviceListView.as_view(), name='mfa_device_list'),
    path('mfa/enroll/', views.MFAEnrollView.as_view(), name='mfa_enroll'),
    path('mfa/confirm/<uuid:device_id>/', views.MFAConfirmView.as_view(), name='mfa_confirm'),
    path('mfa/remove/<uuid:device_id>/', views.MFARemoveView.as_view(), name='mfa_remove'),

    # KYC
    path('kyc/submit/', views.KYCSubmissionView.as_view(), name='kyc_submit'),
    path('kyc/status/', views.KYCStatusView.as_view(), name='kyc_status'),

    # PQC Keys
    path('pqc/keys/', views.PQCKeyListView.as_view(), name='pqc_key_list'),
    path('pqc/rotate/', views.PQCKeyRotateView.as_view(), name='pqc_rotate'),

    # Security & Notifications
    path('security-events/', views.SecurityEventListView.as_view(), name='security_events'),
    path('notifications/', views.NotificationListView.as_view(), name='notifications'),
    path('notifications/<uuid:notification_id>/read/', views.NotificationMarkReadView.as_view(), name='notification_read'),
]
