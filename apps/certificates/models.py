"""
Certificates Models - BlackDeeds Platform
Covers: Land Certificates, Ownership Registry, Transfers, Encumbrances, Valuations
"""

import uuid
from django.db import models
from django.contrib.postgres.fields import ArrayField
from django.utils import timezone
from apps.accounts.models import TimeStampedModel, User


# ─── GEOGRAPHIC / ADMINISTRATIVE ────────────────────────────────────────────

class Province(TimeStampedModel):
    code = models.CharField(max_length=10, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    bps_code = models.CharField(max_length=10, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'provinces'


class Regency(TimeStampedModel):
    province = models.ForeignKey(Province, on_delete=models.PROTECT, related_name='regencies')
    code = models.CharField(max_length=10, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    bps_code = models.CharField(max_length=10, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'regencies'


class District(TimeStampedModel):
    regency = models.ForeignKey(Regency, on_delete=models.PROTECT, related_name='districts')
    code = models.CharField(max_length=10, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    bps_code = models.CharField(max_length=10, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'districts'


class Village(TimeStampedModel):
    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name='villages')
    code = models.CharField(max_length=10, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    bps_code = models.CharField(max_length=10, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'villages'


class LandZone(TimeStampedModel):
    ZONE_TYPES = [
        ('residential', 'Perumahan'),
        ('commercial', 'Komersial'),
        ('industrial', 'Industri'),
        ('agricultural', 'Pertanian'),
        ('forest', 'Hutan'),
        ('conservation', 'Konservasi'),
        ('mixed', 'Campuran'),
        ('government', 'Pemerintah'),
        ('religious', 'Keagamaan'),
    ]
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    zone_type = models.CharField(max_length=20, choices=ZONE_TYPES)
    description = models.TextField(blank=True)
    regulations = models.JSONField(default=dict)
    building_coefficient = models.FloatField(null=True, blank=True)
    floor_coefficient = models.FloatField(null=True, blank=True)
    max_height_meters = models.FloatField(null=True, blank=True)
    min_green_area_pct = models.FloatField(null=True, blank=True)
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = 'land_zones'


# ─── LAND PARCELS ────────────────────────────────────────────────────────────

class LandParcel(TimeStampedModel):
    PARCEL_STATUS = [
        ('available', 'Available'),
        ('registered', 'Registered'),
        ('disputed', 'Disputed'),
        ('encumbered', 'Encumbered'),
        ('mortgaged', 'Mortgaged'),
        ('seized', 'Seized by Court'),
        ('frozen', 'Frozen'),
        ('merged', 'Merged'),
        ('split', 'Split'),
        ('revoked', 'Revoked'),
    ]

    parcel_id = models.CharField(max_length=50, unique=True, db_index=True, help_text='NIB - Nomor Identifikasi Bidang Tanah')
    old_parcel_id = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=PARCEL_STATUS, default='available', db_index=True)

    # Location
    province = models.ForeignKey(Province, on_delete=models.PROTECT)
    regency = models.ForeignKey(Regency, on_delete=models.PROTECT)
    district = models.ForeignKey(District, on_delete=models.PROTECT)
    village = models.ForeignKey(Village, on_delete=models.PROTECT)
    zone = models.ForeignKey(LandZone, on_delete=models.SET_NULL, null=True, blank=True)
    address = models.TextField()
    postal_code = models.CharField(max_length=10, blank=True)
    block_number = models.CharField(max_length=50, blank=True)
    lot_number = models.CharField(max_length=50, blank=True)

    # Physical
    area_sqm = models.DecimalField(max_digits=15, decimal_places=2, help_text='Area in square meters')
    perimeter_m = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    shape_type = models.CharField(max_length=50, blank=True)
    topography = models.CharField(max_length=100, blank=True)
    land_use = models.CharField(max_length=100, blank=True)
    soil_type = models.CharField(max_length=100, blank=True)
    has_buildings = models.BooleanField(default=False)
    building_area_sqm = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)

    # Geographic Coordinates (simplified - no PostGIS required)
    latitude = models.DecimalField(max_digits=11, decimal_places=8, null=True, blank=True)
    longitude = models.DecimalField(max_digits=11, decimal_places=8, null=True, blank=True)
    boundary_coordinates = models.JSONField(default=list, help_text='GeoJSON polygon coordinates')
    coordinate_system = models.CharField(max_length=50, default='WGS84')

    # Survey
    surveyed_at = models.DateField(null=True, blank=True)
    surveyor_name = models.CharField(max_length=255, blank=True)
    surveyor_license = models.CharField(max_length=100, blank=True)
    survey_accuracy_m = models.FloatField(null=True, blank=True)
    survey_reference = models.CharField(max_length=100, blank=True)
    cadastral_map_ref = models.CharField(max_length=100, blank=True)

    # BPN (Badan Pertanahan Nasional)
    bpn_office = models.CharField(max_length=255, blank=True)
    bpn_reference = models.CharField(max_length=100, blank=True, db_index=True)
    bpn_registration_date = models.DateField(null=True, blank=True)

    # Flags
    is_split_from = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='split_into')
    is_merged_from = ArrayField(models.UUIDField(), default=list)

    class Meta:
        db_table = 'land_parcels'
        indexes = [
            models.Index(fields=['parcel_id']),
            models.Index(fields=['status']),
            models.Index(fields=['province', 'regency', 'district', 'village']),
            models.Index(fields=['bpn_reference']),
        ]

    def __str__(self):
        return f"Parcel {self.parcel_id} ({self.area_sqm} m²)"


class ParcelBoundaryPoint(TimeStampedModel):
    parcel = models.ForeignKey(LandParcel, on_delete=models.CASCADE, related_name='boundary_points')
    point_order = models.PositiveIntegerField()
    latitude = models.DecimalField(max_digits=11, decimal_places=8)
    longitude = models.DecimalField(max_digits=11, decimal_places=8)
    elevation_m = models.FloatField(null=True, blank=True)
    point_type = models.CharField(max_length=50, default='vertex')
    marker_id = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = 'parcel_boundary_points'
        unique_together = [('parcel', 'point_order')]
        ordering = ['point_order']


# ─── LAND CERTIFICATES ──────────────────────────────────────────────────────

class LandCertificate(TimeStampedModel):
    CERT_TYPE_CHOICES = [
        ('SHM', 'Sertifikat Hak Milik'),
        ('SHGB', 'Sertifikat Hak Guna Bangunan'),
        ('SHU', 'Sertifikat Hak Usaha'),
        ('SHGU', 'Sertifikat Hak Guna Usaha'),
        ('SHMRS', 'Sertifikat Hak Milik Atas Satuan Rumah Susun'),
        ('SHP', 'Sertifikat Hak Pakai'),
        ('SK', 'Sertifikat Komunal'),
        ('GIRIK', 'Girik/Petok D (Legacy)'),
        ('OTHER', 'Other'),
    ]
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('pending_notary', 'Pending Notary Review'),
        ('pending_bpn', 'Pending BPN Registration'),
        ('active', 'Active'),
        ('suspended', 'Suspended'),
        ('revoked', 'Revoked'),
        ('expired', 'Expired'),
        ('transferred', 'Transferred'),
        ('encumbered', 'Encumbered'),
        ('disputed', 'Under Dispute'),
        ('merged', 'Merged'),
        ('split', 'Split'),
    ]

    certificate_number = models.CharField(max_length=100, unique=True, db_index=True)
    certificate_type = models.CharField(max_length=10, choices=CERT_TYPE_CHOICES, db_index=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='draft', db_index=True)

    # Related
    parcel = models.ForeignKey(LandParcel, on_delete=models.PROTECT, related_name='certificates')
    current_owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_certificates', null=True, blank=True)
    issuing_notary = models.ForeignKey(User, on_delete=models.PROTECT, related_name='issued_certificates', null=True, blank=True)
    issuing_office = models.CharField(max_length=255, blank=True)

    # Dates
    issue_date = models.DateField(null=True, blank=True)
    registration_date = models.DateField(null=True, blank=True, db_index=True)
    expiry_date = models.DateField(null=True, blank=True)
    last_verified_date = models.DateField(null=True, blank=True)

    # Document Hashes (for integrity)
    original_document_hash = models.CharField(max_length=255, blank=True, db_index=True)
    current_document_hash = models.CharField(max_length=255, blank=True, db_index=True)
    document_encryption_key_hash = models.CharField(max_length=255, blank=True)

    # IPFS
    ipfs_cid = models.CharField(max_length=255, blank=True, db_index=True)
    ipfs_encrypted = models.BooleanField(default=True)
    ipfs_pinned = models.BooleanField(default=False)

    # Blockchain
    blockchain_network = models.CharField(max_length=50, blank=True)
    blockchain_tx_hash = models.CharField(max_length=255, blank=True, db_index=True)
    blockchain_block_number = models.PositiveBigIntegerField(null=True, blank=True)
    nft_token_id = models.CharField(max_length=255, blank=True, db_index=True)
    nft_contract_address = models.CharField(max_length=255, blank=True)
    blockchain_minted_at = models.DateTimeField(null=True, blank=True)

    # PQC Signatures
    pqc_signature = models.TextField(blank=True)
    pqc_signature_algorithm = models.CharField(max_length=30, blank=True)
    pqc_signer_key_fingerprint = models.CharField(max_length=128, blank=True)

    # ZK Proof
    zkp_commitment = models.CharField(max_length=255, blank=True, db_index=True)
    zkp_nullifier = models.CharField(max_length=255, blank=True, unique=True, null=True)

    # Valuation
    assessed_value = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    assessed_value_date = models.DateField(null=True, blank=True)
    njop_value = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='IDR')

    # Rights
    rights_duration_years = models.PositiveIntegerField(null=True, blank=True)
    rights_conditions = models.TextField(blank=True)
    land_use_permission = models.CharField(max_length=100, blank=True)

    # Flags
    has_disputes = models.BooleanField(default=False)
    has_encumbrances = models.BooleanField(default=False)
    is_mortgaged = models.BooleanField(default=False)
    is_government_land = models.BooleanField(default=False)
    anti_forgery_verified = models.BooleanField(default=False)
    anti_forgery_verified_at = models.DateTimeField(null=True, blank=True)

    notes = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = 'land_certificates'
        indexes = [
            models.Index(fields=['certificate_number']),
            models.Index(fields=['certificate_type', 'status']),
            models.Index(fields=['current_owner', 'status']),
            models.Index(fields=['ipfs_cid']),
            models.Index(fields=['nft_token_id']),
            models.Index(fields=['blockchain_tx_hash']),
            models.Index(fields=['registration_date']),
        ]

    def __str__(self):
        return f"{self.certificate_number} ({self.certificate_type})"


class CertificateDocument(TimeStampedModel):
    DOC_TYPE_CHOICES = [
        ('certificate', 'Original Certificate'),
        ('deed', 'Deed/Akta'),
        ('survey_map', 'Survey Map'),
        ('site_plan', 'Site Plan'),
        ('letter_of_measurement', 'Letter of Measurement'),
        ('tax_clearance', 'Tax Clearance'),
        ('power_of_attorney', 'Power of Attorney'),
        ('inheritance_letter', 'Inheritance Letter'),
        ('court_order', 'Court Order'),
        ('amendment', 'Amendment'),
        ('supporting', 'Supporting Document'),
    ]

    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='documents')
    document_type = models.CharField(max_length=30, choices=DOC_TYPE_CHOICES)
    document_name = models.CharField(max_length=255)
    document_number = models.CharField(max_length=100, blank=True)
    document_date = models.DateField(null=True, blank=True)

    # Storage
    ipfs_cid = models.CharField(max_length=255, db_index=True)
    ipfs_encrypted = models.BooleanField(default=True)
    file_size_bytes = models.PositiveBigIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)

    # Integrity
    sha256_hash = models.CharField(max_length=64, db_index=True)
    encryption_algorithm = models.CharField(max_length=50, blank=True)
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    # Version
    version = models.PositiveIntegerField(default=1)
    is_current_version = models.BooleanField(default=True)
    supersedes = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='uploaded_documents', null=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        db_table = 'certificate_documents'
        indexes = [
            models.Index(fields=['certificate', 'document_type']),
            models.Index(fields=['ipfs_cid']),
            models.Index(fields=['sha256_hash']),
        ]


# ─── OWNERSHIP REGISTRY ──────────────────────────────────────────────────────

class OwnershipRecord(TimeStampedModel):
    OWNERSHIP_TYPE = [
        ('sole', 'Sole Ownership'),
        ('joint', 'Joint Ownership'),
        ('shared', 'Shared/Undivided'),
        ('corporate', 'Corporate'),
        ('trust', 'Trust'),
        ('government', 'Government'),
        ('cooperative', 'Cooperative'),
        ('inheritance', 'Inheritance (Estate)'),
    ]
    ACQUISITION_METHOD = [
        ('purchase', 'Purchase/Jual Beli'),
        ('inheritance', 'Inheritance/Waris'),
        ('gift', 'Gift/Hibah'),
        ('auction', 'Auction/Lelang'),
        ('court_ruling', 'Court Ruling/Putusan Pengadilan'),
        ('government_grant', 'Government Grant'),
        ('first_registration', 'First Registration/Pendaftaran Pertama'),
        ('merger', 'Merger'),
        ('consolidation', 'Consolidation'),
        ('exchange', 'Exchange/Tukar Menukar'),
        ('inbreng', 'Inbreng (Capital Contribution)'),
    ]

    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='ownership_records')
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='ownership_records')
    ownership_type = models.CharField(max_length=20, choices=OWNERSHIP_TYPE, default='sole')
    acquisition_method = models.CharField(max_length=30, choices=ACQUISITION_METHOD)
    ownership_share = models.DecimalField(max_digits=6, decimal_places=4, default=1.0, help_text='0.0 to 1.0 fraction')
    acquisition_date = models.DateField()
    acquisition_price = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='IDR')
    is_current = models.BooleanField(default=True, db_index=True)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)

    # Notary
    notarized_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='notarized_ownerships')
    deed_number = models.CharField(max_length=100, blank=True)
    deed_date = models.DateField(null=True, blank=True)

    # Blockchain
    blockchain_tx_hash = models.CharField(max_length=255, blank=True, db_index=True)
    blockchain_block_number = models.PositiveBigIntegerField(null=True, blank=True)
    blockchain_network = models.CharField(max_length=50, blank=True)

    # ZK
    zkp_ownership_proof = models.TextField(blank=True)
    zkp_nullifier = models.CharField(max_length=255, blank=True, unique=True, null=True)

    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'ownership_records'
        indexes = [
            models.Index(fields=['certificate', 'is_current']),
            models.Index(fields=['owner', 'is_current']),
            models.Index(fields=['acquisition_date']),
            models.Index(fields=['blockchain_tx_hash']),
        ]

    def __str__(self):
        return f"{self.owner.full_name} → {self.certificate.certificate_number}"


class CoOwner(TimeStampedModel):
    """Co-owners for joint/shared ownership."""
    ownership_record = models.ForeignKey(OwnershipRecord, on_delete=models.CASCADE, related_name='co_owners')
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    ownership_share = models.DecimalField(max_digits=6, decimal_places=4)
    relationship = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'co_owners'
        unique_together = [('ownership_record', 'user')]


# ─── OWNERSHIP TRANSFERS ────────────────────────────────────────────────────

class OwnershipTransfer(TimeStampedModel):
    TRANSFER_STATUS = [
        ('initiated', 'Initiated'),
        ('documents_required', 'Documents Required'),
        ('pending_notary', 'Pending Notary Verification'),
        ('notary_approved', 'Notary Approved'),
        ('pending_bpn', 'Pending BPN'),
        ('pending_bank', 'Pending Bank Release'),
        ('pending_payment', 'Pending Payment'),
        ('payment_confirmed', 'Payment Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('disputed', 'Disputed'),
        ('failed', 'Failed'),
    ]
    TRANSFER_TYPE = [
        ('sale', 'Sale/Jual Beli'),
        ('inheritance', 'Inheritance/Waris'),
        ('gift', 'Gift/Hibah'),
        ('auction', 'Auction/Lelang'),
        ('court_order', 'Court Order'),
        ('merger', 'Corporate Merger'),
        ('exchange', 'Exchange/Tukar Menukar'),
        ('foreclosure', 'Foreclosure/Eksekusi'),
    ]

    transfer_reference = models.CharField(max_length=50, unique=True, db_index=True)
    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='transfers')
    previous_owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='transfers_out')
    new_owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='transfers_in')
    transfer_type = models.CharField(max_length=20, choices=TRANSFER_TYPE)
    status = models.CharField(max_length=30, choices=TRANSFER_STATUS, default='initiated', db_index=True)

    # Financial
    transaction_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='IDR')
    bphtb_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    pph_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    notary_fee = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    total_cost = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    payment_method = models.CharField(max_length=50, blank=True)
    payment_reference = models.CharField(max_length=255, blank=True)
    payment_confirmed_at = models.DateTimeField(null=True, blank=True)

    # Notary
    notary = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='transfer_notarizations')
    deed_number = models.CharField(max_length=100, blank=True)
    deed_date = models.DateField(null=True, blank=True)
    deed_ipfs_cid = models.CharField(max_length=255, blank=True)

    # Bank
    bank_involved = models.BooleanField(default=False)
    bank = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='bank_transfers')
    mortgage_released = models.BooleanField(default=False)
    mortgage_release_date = models.DateField(null=True, blank=True)

    # Timeline
    initiated_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)

    # Blockchain
    blockchain_tx_hash = models.CharField(max_length=255, blank=True, db_index=True)
    blockchain_network = models.CharField(max_length=50, blank=True)
    blockchain_confirmed_at = models.DateTimeField(null=True, blank=True)

    # ZK
    zkp_transfer_proof = models.TextField(blank=True)
    zkp_nullifier = models.CharField(max_length=255, blank=True, unique=True, null=True)

    cancellation_reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'ownership_transfers'
        indexes = [
            models.Index(fields=['certificate', 'status']),
            models.Index(fields=['previous_owner']),
            models.Index(fields=['new_owner']),
            models.Index(fields=['transfer_reference']),
            models.Index(fields=['status', 'created_at']),
        ]

    def __str__(self):
        return f"Transfer {self.transfer_reference}"


class TransferDocument(TimeStampedModel):
    transfer = models.ForeignKey(OwnershipTransfer, on_delete=models.CASCADE, related_name='documents')
    document_type = models.CharField(max_length=50)
    document_name = models.CharField(max_length=255)
    ipfs_cid = models.CharField(max_length=255, db_index=True)
    sha256_hash = models.CharField(max_length=64)
    is_required = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='uploaded_transfer_docs', null=True, blank=True)

    class Meta:
        db_table = 'transfer_documents'


class TransferApproval(TimeStampedModel):
    APPROVER_ROLE = [
        ('notary', 'Notary'),
        ('bpn', 'BPN Office'),
        ('bank', 'Bank/Mortgagee'),
        ('tax_office', 'Tax Office'),
        ('court', 'Court'),
        ('system', 'Automated System'),
    ]
    STATUS_CHOICES = [('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('skipped', 'Skipped')]

    transfer = models.ForeignKey(OwnershipTransfer, on_delete=models.CASCADE, related_name='approvals')
    approver_role = models.CharField(max_length=20, choices=APPROVER_ROLE)
    approver = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    approval_order = models.PositiveIntegerField(default=1)
    approved_at = models.DateTimeField(null=True, blank=True)
    comments = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)
    signature = models.TextField(blank=True)
    pqc_signature = models.TextField(blank=True)

    class Meta:
        db_table = 'transfer_approvals'
        ordering = ['approval_order']


# ─── ENCUMBRANCES & MORTGAGES ───────────────────────────────────────────────

class Encumbrance(TimeStampedModel):
    ENCUMBRANCE_TYPE = [
        ('mortgage', 'Mortgage/Hak Tanggungan'),
        ('lien', 'Lien'),
        ('easement', 'Easement/Hak Jalan'),
        ('lease', 'Long Lease/Hak Sewa'),
        ('seizure', 'Court Seizure/Sita'),
        ('restriction', 'Use Restriction'),
        ('covenant', 'Covenant'),
    ]
    STATUS_CHOICES = [('active', 'Active'), ('released', 'Released'), ('expired', 'Expired'), ('cancelled', 'Cancelled')]

    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='encumbrances')
    encumbrance_type = models.CharField(max_length=20, choices=ENCUMBRANCE_TYPE, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', db_index=True)
    encumbrance_number = models.CharField(max_length=100, unique=True, db_index=True)
    beneficiary = models.ForeignKey(User, on_delete=models.PROTECT, related_name='encumbrance_beneficiary', null=True, blank=True)
    beneficiary_name = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='IDR')
    rank = models.PositiveIntegerField(default=1, help_text='Priority rank (1 = first charge)')
    registered_date = models.DateField()
    effective_date = models.DateField()
    expiry_date = models.DateField(null=True, blank=True)
    released_date = models.DateField(null=True, blank=True)
    release_ipfs_cid = models.CharField(max_length=255, blank=True)
    notary = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='encumbrance_notary')
    deed_number = models.CharField(max_length=100, blank=True)
    terms = models.TextField(blank=True)
    blockchain_tx_hash = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'encumbrances'
        indexes = [
            models.Index(fields=['certificate', 'status']),
            models.Index(fields=['encumbrance_type', 'status']),
        ]


class Mortgage(TimeStampedModel):
    MORTGAGE_STATUS = [
        ('active', 'Active'),
        ('partially_paid', 'Partially Paid'),
        ('paid_off', 'Paid Off'),
        ('in_default', 'In Default'),
        ('foreclosed', 'Foreclosed'),
        ('released', 'Released'),
    ]

    encumbrance = models.OneToOneField(Encumbrance, on_delete=models.PROTECT, related_name='mortgage')
    lender = models.ForeignKey(User, on_delete=models.PROTECT, related_name='mortgages_lent')
    borrower = models.ForeignKey(User, on_delete=models.PROTECT, related_name='mortgages_borrowed')
    principal_amount = models.DecimalField(max_digits=20, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2)
    interest_type = models.CharField(max_length=20, choices=[('fixed', 'Fixed'), ('variable', 'Variable'), ('mixed', 'Mixed')])
    term_months = models.PositiveIntegerField()
    monthly_payment = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    outstanding_balance = models.DecimalField(max_digits=20, decimal_places=2)
    status = models.CharField(max_length=20, choices=MORTGAGE_STATUS, default='active', db_index=True)
    disbursement_date = models.DateField()
    maturity_date = models.DateField()
    loan_reference = models.CharField(max_length=100, unique=True)
    ltv_ratio = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'mortgages'
        indexes = [models.Index(fields=['lender', 'status']), models.Index(fields=['borrower', 'status'])]


# ─── LAND DISPUTES ──────────────────────────────────────────────────────────

class LandDispute(TimeStampedModel):
    DISPUTE_TYPE = [
        ('boundary', 'Boundary Dispute'),
        ('ownership', 'Ownership Dispute'),
        ('inheritance', 'Inheritance Dispute'),
        ('fraud', 'Fraud/Forgery'),
        ('encroachment', 'Encroachment'),
        ('administrative', 'Administrative Error'),
    ]
    STATUS_CHOICES = [
        ('filed', 'Filed'),
        ('under_review', 'Under Review'),
        ('mediation', 'In Mediation'),
        ('litigation', 'In Litigation'),
        ('resolved', 'Resolved'),
        ('dismissed', 'Dismissed'),
    ]

    dispute_number = models.CharField(max_length=50, unique=True, db_index=True)
    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='disputes')
    dispute_type = models.CharField(max_length=20, choices=DISPUTE_TYPE)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='filed', db_index=True)
    claimant = models.ForeignKey(User, on_delete=models.PROTECT, related_name='disputes_filed')
    respondent = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='disputes_against')
    description = models.TextField()
    evidence_ipfs_cids = ArrayField(models.CharField(max_length=255), default=list)
    filed_date = models.DateField()
    resolution_date = models.DateField(null=True, blank=True)
    resolution_description = models.TextField(blank=True)
    court_reference = models.CharField(max_length=100, blank=True)
    mediator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='mediated_disputes')

    class Meta:
        db_table = 'land_disputes'
        indexes = [models.Index(fields=['certificate', 'status']), models.Index(fields=['claimant'])]


# ─── VALUATIONS ─────────────────────────────────────────────────────────────

class LandValuation(TimeStampedModel):
    VALUATION_PURPOSE = [
        ('sale', 'Sale'), ('mortgage', 'Mortgage'), ('insurance', 'Insurance'),
        ('tax', 'Tax Assessment'), ('legal', 'Legal Proceedings'), ('internal', 'Internal'),
    ]

    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='valuations')
    parcel = models.ForeignKey(LandParcel, on_delete=models.PROTECT, related_name='valuations')
    valuation_date = models.DateField()
    purpose = models.CharField(max_length=20, choices=VALUATION_PURPOSE)
    market_value = models.DecimalField(max_digits=20, decimal_places=2)
    assessed_value = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    njop_value = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='IDR')
    value_per_sqm = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    methodology = models.CharField(max_length=100, blank=True)
    appraiser_name = models.CharField(max_length=255, blank=True)
    appraiser_license = models.CharField(max_length=100, blank=True)
    appraiser_firm = models.CharField(max_length=255, blank=True)
    report_ipfs_cid = models.CharField(max_length=255, blank=True)
    validity_months = models.PositiveIntegerField(default=6)
    is_certified = models.BooleanField(default=False)
    market_conditions = models.TextField(blank=True)
    comparable_sales = models.JSONField(default=list)

    class Meta:
        db_table = 'land_valuations'
        indexes = [models.Index(fields=['certificate', 'valuation_date']), models.Index(fields=['parcel'])]


# ─── CERTIFICATE VERIFICATION ────────────────────────────────────────────────

class CertificateVerification(TimeStampedModel):
    VERIFICATION_TYPE = [
        ('anti_forgery', 'Anti-Forgery Check'),
        ('ownership', 'Ownership Verification'),
        ('blockchain', 'Blockchain Verification'),
        ('ipfs', 'IPFS Integrity Check'),
        ('pqc_signature', 'PQC Signature Check'),
        ('zkp', 'Zero-Knowledge Proof'),
        ('bpn', 'BPN Official Check'),
        ('full', 'Full Verification'),
    ]
    RESULT_CHOICES = [('valid', 'Valid'), ('invalid', 'Invalid'), ('inconclusive', 'Inconclusive'), ('error', 'Error')]

    certificate = models.ForeignKey(LandCertificate, on_delete=models.PROTECT, related_name='verifications')
    verification_type = models.CharField(max_length=20, choices=VERIFICATION_TYPE, db_index=True)
    result = models.CharField(max_length=20, choices=RESULT_CHOICES, db_index=True)
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    verification_hash = models.CharField(max_length=255, blank=True)
    details = models.JSONField(default=dict)
    errors = models.JSONField(default=list)
    is_automated = models.BooleanField(default=True)
    requester_ip = models.GenericIPAddressField(null=True, blank=True)
    purpose = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'certificate_verifications'
        indexes = [
            models.Index(fields=['certificate', 'verification_type']),
            models.Index(fields=['result']),
            models.Index(fields=['created_at']),
        ]
