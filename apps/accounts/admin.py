"""
BlackDeeds Django Admin Configuration
Enterprise-grade admin with full model registration
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html
from apps.accounts.models import (
    User, UserProfile, UserRole, Role, RolePermission, Permission,
    MFADevice, MFABackupCode, MFAChallenge, OAuthSession,
    SecurityEvent, IPBlocklist, TrustedDevice,
    KYCSubmission, AMLScreening, SuspiciousActivityReport,
    EmailVerificationToken, PasswordResetToken,
    PQCKeyPair, PQCSignature, Notification,
)
from apps.certificates.models import (
    Province, Regency, District, Village, LandZone,
    LandParcel, ParcelBoundaryPoint,
    LandCertificate, CertificateDocument,
    OwnershipRecord, CoOwner,
    OwnershipTransfer, TransferDocument, TransferApproval,
    Encumbrance, Mortgage, LandDispute, LandValuation,
    CertificateVerification,
)
from apps.blockchain.models import (
    BlockchainNetwork, SmartContract, BlockchainTransaction,
    NFTToken, BlockchainNodeHealth, BlockchainWallet,
    IPFSNode, IPFSRecord, IPFSPin, IPFSAccessLog,
    ZKPCircuit, ZKProof, ZKPVerificationRequest,
    AuditLog, AuditLogArchive,
    ComplianceRule, ComplianceCheck, RegulatoryReport,
    FraudRule, FraudAlert, FraudCase,
    NotaryProfile, NotaryDeed, NotaryVerification,
    BankProfile, BankMortgageApplication, BankOwnershipQuery,
    DeveloperProfile, PropertyProject, PropertyUnit,
)

admin.site.site_header = 'BlackDeeds Administration'
admin.site.site_title = 'BlackDeeds Admin'
admin.site.index_title = 'Blockchain Land Certificate Platform'


# ─── ACCOUNTS ────────────────────────────────────────────────────────────────

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ['email', 'full_name', 'user_type', 'status', 'kyc_verified', 'is_mfa_enabled', 'created_at']
    list_filter = ['user_type', 'status', 'kyc_verified', 'is_mfa_enabled', 'is_staff']
    search_fields = ['email', 'username', 'first_name', 'last_name', 'national_id', 'license_number']
    ordering = ['-created_at']
    readonly_fields = ['id', 'created_at', 'updated_at', 'last_login', 'last_login_ip', 'login_count']
    fieldsets = (
        ('Authentication', {'fields': ('email', 'username', 'password')}),
        ('Personal Info', {'fields': ('first_name', 'last_name', 'phone_number', 'national_id', 'date_of_birth')}),
        ('Organization', {'fields': ('organization_name', 'organization_type', 'license_number', 'tax_id')}),
        ('Status & Verification', {'fields': ('user_type', 'status', 'is_verified', 'email_verified', 'phone_verified', 'kyc_verified', 'kyc_level')}),
        ('MFA', {'fields': ('is_mfa_enabled', 'mfa_required')}),
        ('PQC Keys', {'fields': ('pqc_public_key', 'pqc_signing_key', 'pqc_key_version')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Security', {'fields': ('failed_login_count', 'last_login_ip', 'login_count', 'force_password_change')}),
        ('Timestamps', {'fields': ('created_at', 'updated_at', 'last_login')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('email', 'username', 'user_type', 'password1', 'password2')}),
    )


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'city', 'province', 'country', 'language']
    search_fields = ['user__email', 'city']


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_name', 'portal', 'level', 'is_active', 'is_system_role']
    list_filter = ['portal', 'is_active', 'is_system_role']
    search_fields = ['name', 'display_name']


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'resource', 'action', 'is_active']
    list_filter = ['resource', 'is_active']
    search_fields = ['code', 'name']


@admin.register(MFADevice)
class MFADeviceAdmin(admin.ModelAdmin):
    list_display = ['user', 'device_type', 'name', 'is_primary', 'is_confirmed', 'is_active', 'last_used_at']
    list_filter = ['device_type', 'is_confirmed', 'is_active']
    search_fields = ['user__email', 'name']


@admin.register(SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ['user', 'event_type', 'severity', 'ip_address', 'risk_score', 'is_resolved', 'created_at']
    list_filter = ['event_type', 'severity', 'is_resolved']
    search_fields = ['user__email', 'ip_address']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'


@admin.register(KYCSubmission)
class KYCSubmissionAdmin(admin.ModelAdmin):
    list_display = ['submission_number', 'user', 'kyc_level', 'status', 'risk_level', 'pep_match', 'sanctions_match', 'created_at']
    list_filter = ['kyc_level', 'status', 'risk_level', 'pep_match', 'sanctions_match']
    search_fields = ['submission_number', 'user__email', 'id_number']
    readonly_fields = ['submission_number', 'created_at']


@admin.register(AMLScreening)
class AMLScreeningAdmin(admin.ModelAdmin):
    list_display = ['user', 'screening_type', 'result', 'match_score', 'is_reviewed', 'created_at']
    list_filter = ['screening_type', 'result', 'is_reviewed']


@admin.register(PQCKeyPair)
class PQCKeyPairAdmin(admin.ModelAdmin):
    list_display = ['user', 'algorithm', 'purpose', 'key_version', 'is_active', 'is_compromised', 'activated_at']
    list_filter = ['algorithm', 'purpose', 'is_active', 'is_compromised']
    readonly_fields = ['fingerprint', 'activated_at']


@admin.register(IPBlocklist)
class IPBlocklistAdmin(admin.ModelAdmin):
    list_display = ['ip_address', 'reason', 'block_type', 'is_active', 'expires_at', 'created_at']
    list_filter = ['block_type', 'is_active']
    search_fields = ['ip_address', 'reason']


# ─── CERTIFICATES ─────────────────────────────────────────────────────────────

@admin.register(Province)
class ProvinceAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'bps_code', 'is_active']
    search_fields = ['code', 'name']


@admin.register(Regency)
class RegencyAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'province', 'is_active']
    list_filter = ['province', 'is_active']
    search_fields = ['code', 'name']


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'regency']
    search_fields = ['code', 'name']


@admin.register(Village)
class VillageAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'district']
    search_fields = ['code', 'name']


@admin.register(LandParcel)
class LandParcelAdmin(admin.ModelAdmin):
    list_display = ['parcel_id', 'status', 'area_sqm', 'province', 'regency', 'bpn_reference', 'created_at']
    list_filter = ['status', 'province']
    search_fields = ['parcel_id', 'address', 'bpn_reference']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(LandCertificate)
class LandCertificateAdmin(admin.ModelAdmin):
    list_display = ['certificate_number', 'certificate_type', 'status', 'current_owner', 'anti_forgery_verified', 'nft_token_id', 'created_at']
    list_filter = ['certificate_type', 'status', 'anti_forgery_verified', 'is_mortgaged', 'has_disputes']
    search_fields = ['certificate_number', 'blockchain_tx_hash', 'nft_token_id', 'ipfs_cid']
    readonly_fields = ['id', 'created_at', 'updated_at', 'original_document_hash', 'blockchain_minted_at']
    date_hierarchy = 'created_at'


@admin.register(OwnershipRecord)
class OwnershipRecordAdmin(admin.ModelAdmin):
    list_display = ['certificate', 'owner', 'ownership_type', 'acquisition_method', 'is_current', 'acquisition_date']
    list_filter = ['ownership_type', 'acquisition_method', 'is_current']
    search_fields = ['certificate__certificate_number', 'owner__email', 'deed_number']


@admin.register(OwnershipTransfer)
class OwnershipTransferAdmin(admin.ModelAdmin):
    list_display = ['transfer_reference', 'certificate', 'previous_owner', 'new_owner', 'transfer_type', 'status', 'transaction_amount', 'created_at']
    list_filter = ['transfer_type', 'status', 'bank_involved']
    search_fields = ['transfer_reference', 'certificate__certificate_number', 'blockchain_tx_hash']
    readonly_fields = ['transfer_reference', 'created_at', 'updated_at']
    date_hierarchy = 'created_at'


@admin.register(Encumbrance)
class EncumbranceAdmin(admin.ModelAdmin):
    list_display = ['encumbrance_number', 'certificate', 'encumbrance_type', 'status', 'amount', 'rank', 'registered_date']
    list_filter = ['encumbrance_type', 'status']
    search_fields = ['encumbrance_number', 'certificate__certificate_number']


@admin.register(Mortgage)
class MortgageAdmin(admin.ModelAdmin):
    list_display = ['loan_reference', 'lender', 'borrower', 'principal_amount', 'interest_rate', 'outstanding_balance', 'status', 'maturity_date']
    list_filter = ['status', 'interest_type']
    search_fields = ['loan_reference', 'lender__email', 'borrower__email']


@admin.register(LandDispute)
class LandDisputeAdmin(admin.ModelAdmin):
    list_display = ['dispute_number', 'certificate', 'dispute_type', 'status', 'claimant', 'filed_date']
    list_filter = ['dispute_type', 'status']
    search_fields = ['dispute_number', 'certificate__certificate_number']


@admin.register(CertificateVerification)
class CertificateVerificationAdmin(admin.ModelAdmin):
    list_display = ['certificate', 'verification_type', 'result', 'is_automated', 'created_at']
    list_filter = ['verification_type', 'result', 'is_automated']
    date_hierarchy = 'created_at'


# ─── BLOCKCHAIN ───────────────────────────────────────────────────────────────

@admin.register(BlockchainNetwork)
class BlockchainNetworkAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_name', 'chain_id', 'network_type', 'health_status', 'is_active', 'is_default']
    list_filter = ['network_type', 'health_status', 'is_active']


@admin.register(BlockchainTransaction)
class BlockchainTransactionAdmin(admin.ModelAdmin):
    list_display = ['tx_hash_short', 'network', 'tx_type', 'status', 'from_address_short', 'confirmations', 'created_at']
    list_filter = ['tx_type', 'status', 'network']
    search_fields = ['tx_hash', 'from_address', 'to_address']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'

    def tx_hash_short(self, obj):
        if obj.tx_hash:
            return f"{obj.tx_hash[:10]}...{obj.tx_hash[-6:]}"
        return '-'
    tx_hash_short.short_description = 'TX Hash'

    def from_address_short(self, obj):
        if obj.from_address:
            return f"{obj.from_address[:8]}...{obj.from_address[-4:]}"
        return '-'
    from_address_short.short_description = 'From'


@admin.register(SmartContract)
class SmartContractAdmin(admin.ModelAdmin):
    list_display = ['name', 'network', 'contract_type', 'address', 'version', 'is_active', 'verified_on_explorer']
    list_filter = ['contract_type', 'network', 'is_active']
    search_fields = ['name', 'address']


@admin.register(NFTToken)
class NFTTokenAdmin(admin.ModelAdmin):
    list_display = ['token_id', 'network', 'current_owner_address', 'status', 'minted_at']
    list_filter = ['status', 'network']
    search_fields = ['token_id', 'current_owner_address']


# ─── IPFS ─────────────────────────────────────────────────────────────────────

@admin.register(IPFSNode)
class IPFSNodeAdmin(admin.ModelAdmin):
    list_display = ['name', 'api_url', 'is_primary', 'is_active', 'latency_ms', 'last_health_check']
    list_filter = ['is_active', 'is_primary']


@admin.register(IPFSRecord)
class IPFSRecordAdmin(admin.ModelAdmin):
    list_display = ['cid_short', 'content_type', 'status', 'file_name', 'file_size_bytes', 'is_encrypted', 'pin_count', 'created_at']
    list_filter = ['content_type', 'status', 'is_encrypted']
    search_fields = ['cid', 'file_name', 'sha256_hash']
    readonly_fields = ['created_at']

    def cid_short(self, obj):
        return f"{obj.cid[:20]}..." if obj.cid else '-'
    cid_short.short_description = 'CID'


# ─── ZKP ──────────────────────────────────────────────────────────────────────

@admin.register(ZKPCircuit)
class ZKPCircuitAdmin(admin.ModelAdmin):
    list_display = ['name', 'circuit_type', 'version', 'proof_system', 'is_active']
    list_filter = ['circuit_type', 'proof_system', 'is_active']


@admin.register(ZKProof)
class ZKProofAdmin(admin.ModelAdmin):
    list_display = ['proof_hash_short', 'circuit', 'prover', 'status', 'generated_at', 'expires_at']
    list_filter = ['status', 'circuit']
    search_fields = ['commitment', 'nullifier', 'prover__email']
    readonly_fields = ['created_at']

    def proof_hash_short(self, obj):
        return f"{obj.proof_hash[:16]}..." if obj.proof_hash else '-'
    proof_hash_short.short_description = 'Proof Hash'


# ─── AUDIT ─────────────────────────────────────────────────────────────────────

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['action', 'resource_type', 'resource_id', 'user', 'ip_address', 'is_success', 'portal', 'created_at']
    list_filter = ['action', 'resource_type', 'is_success', 'portal', 'is_sensitive']
    search_fields = ['resource_id', 'user__email', 'ip_address', 'correlation_id']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'

    def has_add_permission(self, request):
        return False  # Audit logs are system-generated only

    def has_change_permission(self, request, obj=None):
        return False  # Immutable


# ─── COMPLIANCE ───────────────────────────────────────────────────────────────

@admin.register(ComplianceRule)
class ComplianceRuleAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'category', 'severity', 'is_active', 'is_blocking', 'effective_date']
    list_filter = ['category', 'severity', 'is_active', 'is_blocking']
    search_fields = ['code', 'name', 'regulatory_reference']


@admin.register(ComplianceCheck)
class ComplianceCheckAdmin(admin.ModelAdmin):
    list_display = ['rule', 'subject_user', 'subject_object_type', 'status', 'score', 'is_automated', 'created_at']
    list_filter = ['status', 'is_automated', 'rule__category']
    date_hierarchy = 'created_at'


@admin.register(RegulatoryReport)
class RegulatoryReportAdmin(admin.ModelAdmin):
    list_display = ['report_number', 'report_type', 'status', 'reporting_entity', 'period_start', 'period_end', 'submitted_at']
    list_filter = ['report_type', 'status']
    search_fields = ['report_number']


# ─── FRAUD ────────────────────────────────────────────────────────────────────

@admin.register(FraudRule)
class FraudRuleAdmin(admin.ModelAdmin):
    list_display = ['name', 'rule_type', 'threshold_score', 'is_active', 'triggers_alert', 'triggers_block']
    list_filter = ['rule_type', 'is_active', 'triggers_block']


@admin.register(FraudAlert)
class FraudAlertAdmin(admin.ModelAdmin):
    list_display = ['alert_number', 'rule', 'subject_user', 'severity', 'fraud_score', 'status', 'sar_filed', 'created_at']
    list_filter = ['severity', 'status', 'sar_filed']
    search_fields = ['alert_number', 'subject_user__email']
    date_hierarchy = 'created_at'


@admin.register(FraudCase)
class FraudCaseAdmin(admin.ModelAdmin):
    list_display = ['case_number', 'status', 'estimated_loss', 'assigned_investigator', 'opened_at']
    list_filter = ['status']
    search_fields = ['case_number', 'police_report_number']


# ─── NOTARY ───────────────────────────────────────────────────────────────────

@admin.register(NotaryProfile)
class NotaryProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'license_number', 'license_type', 'status', 'total_deeds_issued', 'verified_by_ministry']
    list_filter = ['license_type', 'status', 'is_ppat', 'verified_by_ministry']
    search_fields = ['license_number', 'user__email', 'office_name']


@admin.register(NotaryDeed)
class NotaryDeedAdmin(admin.ModelAdmin):
    list_display = ['deed_number', 'notary', 'deed_type', 'status', 'deed_date', 'transaction_value', 'signed_at']
    list_filter = ['deed_type', 'status']
    search_fields = ['deed_number', 'registration_number']
    date_hierarchy = 'deed_date'


@admin.register(NotaryVerification)
class NotaryVerificationAdmin(admin.ModelAdmin):
    list_display = ['notary', 'certificate', 'status', 'verification_date', 'fee_charged']
    list_filter = ['status']


# ─── BANK ─────────────────────────────────────────────────────────────────────

@admin.register(BankProfile)
class BankProfileAdmin(admin.ModelAdmin):
    list_display = ['bank_name', 'bank_code', 'bank_type', 'is_verified', 'can_issue_mortgage']
    list_filter = ['bank_type', 'is_verified']
    search_fields = ['bank_name', 'bank_code', 'swift_code']


@admin.register(BankMortgageApplication)
class BankMortgageApplicationAdmin(admin.ModelAdmin):
    list_display = ['application_number', 'bank', 'applicant', 'requested_amount', 'status', 'ownership_verified', 'submitted_at']
    list_filter = ['status', 'ownership_verified']
    search_fields = ['application_number', 'applicant__email']
    date_hierarchy = 'created_at'


@admin.register(BankOwnershipQuery)
class BankOwnershipQueryAdmin(admin.ModelAdmin):
    list_display = ['bank', 'queried_by', 'certificate', 'result', 'zkp_used', 'created_at']
    list_filter = ['result', 'zkp_used']


# ─── PROPERTY DEVELOPER ───────────────────────────────────────────────────────

@admin.register(DeveloperProfile)
class DeveloperProfileAdmin(admin.ModelAdmin):
    list_display = ['company_name', 'user', 'status', 'total_projects', 'active_projects', 'credit_rating']
    list_filter = ['status']
    search_fields = ['company_name', 'npwp', 'nib_company']


@admin.register(PropertyProject)
class PropertyProjectAdmin(admin.ModelAdmin):
    list_display = ['project_name', 'project_code', 'developer', 'project_type', 'status', 'total_units', 'sold_units', 'start_date']
    list_filter = ['project_type', 'status', 'province']
    search_fields = ['project_name', 'project_code']


@admin.register(PropertyUnit)
class PropertyUnitAdmin(admin.ModelAdmin):
    list_display = ['unit_number', 'project', 'block', 'unit_type', 'land_area_sqm', 'price', 'status', 'buyer']
    list_filter = ['status', 'unit_type', 'project']
    search_fields = ['unit_number', 'project__project_name']


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['user', 'title', 'channel', 'status', 'sent_at', 'created_at']
    list_filter = ['channel', 'status', 'category']
    search_fields = ['user__email', 'title']
