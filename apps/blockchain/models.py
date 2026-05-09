"""
Blockchain Models - Multi-chain Support
"""
import uuid
from django.db import models
from django.contrib.postgres.fields import ArrayField
from apps.accounts.models import TimeStampedModel, User


class BlockchainNetwork(TimeStampedModel):
    NETWORK_TYPE = [('mainnet', 'Mainnet'), ('testnet', 'Testnet'), ('private', 'Private'), ('custom', 'Custom')]
    CONSENSUS = [('pow', 'PoW'), ('pos', 'PoS'), ('poa', 'PoA'), ('pbft', 'PBFT'), ('custom', 'Custom')]

    name = models.CharField(max_length=50, unique=True)
    display_name = models.CharField(max_length=100)
    chain_id = models.PositiveBigIntegerField(unique=True)
    network_type = models.CharField(max_length=20, choices=NETWORK_TYPE)
    consensus = models.CharField(max_length=20, choices=CONSENSUS)
    rpc_url = models.URLField()
    ws_url = models.URLField(blank=True)
    explorer_url = models.URLField(blank=True)
    native_currency = models.CharField(max_length=10, default='ETH')
    native_decimals = models.PositiveIntegerField(default=18)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    block_time_seconds = models.FloatField(default=12.0)
    confirmations_required = models.PositiveIntegerField(default=12)
    gas_price_gwei = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    max_gas_limit = models.PositiveBigIntegerField(default=30000000)
    supports_eip1559 = models.BooleanField(default=True)
    health_status = models.CharField(max_length=20, default='unknown', choices=[('healthy', 'Healthy'), ('degraded', 'Degraded'), ('down', 'Down'), ('unknown', 'Unknown')])
    last_checked_at = models.DateTimeField(null=True, blank=True)
    extra_config = models.JSONField(default=dict)

    class Meta:
        db_table = 'blockchain_networks'


class SmartContract(TimeStampedModel):
    CONTRACT_TYPE = [
        ('nft', 'NFT Certificate'),
        ('registry', 'Ownership Registry'),
        ('transfer', 'Transfer Manager'),
        ('escrow', 'Escrow'),
        ('zkp_verifier', 'ZKP Verifier'),
        ('access_control', 'Access Control'),
        ('proxy', 'Proxy/Upgradeable'),
    ]

    network = models.ForeignKey(BlockchainNetwork, on_delete=models.PROTECT, related_name='contracts')
    contract_type = models.CharField(max_length=20, choices=CONTRACT_TYPE)
    name = models.CharField(max_length=100)
    address = models.CharField(max_length=42, db_index=True)
    abi = models.JSONField(default=list)
    bytecode_hash = models.CharField(max_length=66, blank=True)
    deployed_at_block = models.PositiveBigIntegerField(null=True, blank=True)
    deployed_at = models.DateTimeField(null=True, blank=True)
    deployer_address = models.CharField(max_length=42, blank=True)
    deploy_tx_hash = models.CharField(max_length=66, blank=True)
    version = models.CharField(max_length=20, default='1.0.0')
    is_active = models.BooleanField(default=True)
    is_upgradeable = models.BooleanField(default=False)
    implementation_address = models.CharField(max_length=42, blank=True)
    audit_report_ipfs_cid = models.CharField(max_length=255, blank=True)
    verified_on_explorer = models.BooleanField(default=False)

    class Meta:
        db_table = 'smart_contracts'
        unique_together = [('network', 'address')]
        indexes = [models.Index(fields=['address']), models.Index(fields=['contract_type', 'is_active'])]


class BlockchainTransaction(TimeStampedModel):
    TX_TYPE = [
        ('mint_nft', 'Mint NFT Certificate'),
        ('transfer_nft', 'Transfer NFT'),
        ('burn_nft', 'Burn NFT'),
        ('register_ownership', 'Register Ownership'),
        ('update_ownership', 'Update Ownership'),
        ('add_encumbrance', 'Add Encumbrance'),
        ('remove_encumbrance', 'Remove Encumbrance'),
        ('submit_zkp', 'Submit ZK Proof'),
        ('revoke_certificate', 'Revoke Certificate'),
        ('verify', 'Verification'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('submitted', 'Submitted'),
        ('mining', 'Mining'),
        ('confirmed', 'Confirmed'),
        ('failed', 'Failed'),
        ('reverted', 'Reverted'),
        ('dropped', 'Dropped'),
    ]

    network = models.ForeignKey(BlockchainNetwork, on_delete=models.PROTECT, related_name='transactions')
    contract = models.ForeignKey(SmartContract, on_delete=models.PROTECT, related_name='transactions', null=True, blank=True)
    tx_type = models.CharField(max_length=30, choices=TX_TYPE, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    tx_hash = models.CharField(max_length=66, unique=True, null=True, blank=True, db_index=True)
    from_address = models.CharField(max_length=42, db_index=True)
    to_address = models.CharField(max_length=42, blank=True)
    nonce = models.PositiveBigIntegerField(null=True, blank=True)
    gas_limit = models.PositiveBigIntegerField(null=True, blank=True)
    gas_price_gwei = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    gas_used = models.PositiveBigIntegerField(null=True, blank=True)
    max_fee_per_gas = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    max_priority_fee = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    value_wei = models.CharField(max_length=78, default='0')
    block_number = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    block_hash = models.CharField(max_length=66, blank=True)
    transaction_index = models.PositiveIntegerField(null=True, blank=True)
    confirmations = models.PositiveIntegerField(default=0)
    input_data = models.TextField(blank=True)
    function_name = models.CharField(max_length=100, blank=True)
    function_params = models.JSONField(default=dict)
    event_logs = models.JSONField(default=list)
    revert_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    retry_count = models.PositiveIntegerField(default=0)
    initiated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    related_certificate_id = models.UUIDField(null=True, blank=True, db_index=True)
    related_transfer_id = models.UUIDField(null=True, blank=True)
    raw_receipt = models.JSONField(default=dict)

    class Meta:
        db_table = 'blockchain_transactions'
        indexes = [
            models.Index(fields=['tx_hash']),
            models.Index(fields=['status', 'network']),
            models.Index(fields=['related_certificate_id']),
            models.Index(fields=['from_address']),
            models.Index(fields=['block_number']),
        ]


class NFTToken(TimeStampedModel):
    STATUS_CHOICES = [('minted', 'Minted'), ('transferred', 'Transferred'), ('burned', 'Burned'), ('frozen', 'Frozen')]

    network = models.ForeignKey(BlockchainNetwork, on_delete=models.PROTECT)
    contract = models.ForeignKey(SmartContract, on_delete=models.PROTECT)
    token_id = models.CharField(max_length=78, db_index=True)
    token_uri = models.URLField(blank=True)
    metadata_ipfs_cid = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict)
    current_owner_address = models.CharField(max_length=42, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='minted')
    mint_tx = models.ForeignKey(BlockchainTransaction, on_delete=models.PROTECT, related_name='minted_nfts')
    minted_at = models.DateTimeField(null=True, blank=True)
    certificate_id = models.UUIDField(unique=True, db_index=True)
    royalty_bps = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'nft_tokens'
        unique_together = [('network', 'contract', 'token_id')]


class BlockchainNodeHealth(TimeStampedModel):
    network = models.ForeignKey(BlockchainNetwork, on_delete=models.PROTECT, related_name='health_checks')
    node_url = models.URLField()
    is_synced = models.BooleanField(default=False)
    current_block = models.PositiveBigIntegerField(null=True, blank=True)
    peer_count = models.PositiveIntegerField(null=True, blank=True)
    latency_ms = models.FloatField(null=True, blank=True)
    gas_price_gwei = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        db_table = 'blockchain_node_health'
        indexes = [models.Index(fields=['network', 'created_at'])]


class BlockchainWallet(TimeStampedModel):
    WALLET_TYPE = [('hot', 'Hot Wallet'), ('cold', 'Cold Wallet'), ('multisig', 'Multi-sig'), ('custodial', 'Custodial')]

    network = models.ForeignKey(BlockchainNetwork, on_delete=models.PROTECT)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blockchain_wallets', null=True, blank=True)
    address = models.CharField(max_length=42, db_index=True)
    wallet_type = models.CharField(max_length=20, choices=WALLET_TYPE)
    encrypted_private_key = models.TextField(blank=True)
    public_key = models.TextField(blank=True)
    hd_path = models.CharField(max_length=50, blank=True)
    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    balance_wei = models.CharField(max_length=78, default='0')
    last_balance_update = models.DateTimeField(null=True, blank=True)
    nonce = models.PositiveBigIntegerField(default=0)
    label = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'blockchain_wallets'
        unique_together = [('network', 'address')]


# ─── IPFS STORAGE ────────────────────────────────────────────────────────────

class IPFSNode(TimeStampedModel):
    name = models.CharField(max_length=100)
    api_url = models.URLField()
    gateway_url = models.URLField()
    is_active = models.BooleanField(default=True)
    is_primary = models.BooleanField(default=False)
    version = models.CharField(max_length=30, blank=True)
    peer_id = models.CharField(max_length=255, blank=True)
    latency_ms = models.FloatField(null=True, blank=True)
    last_health_check = models.DateTimeField(null=True, blank=True)
    total_storage_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    available_storage_bytes = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'ipfs_nodes'


class IPFSRecord(TimeStampedModel):
    STATUS_CHOICES = [('uploading', 'Uploading'), ('uploaded', 'Uploaded'), ('pinned', 'Pinned'), ('unpinned', 'Unpinned'), ('failed', 'Failed'), ('deleted', 'Deleted')]
    CONTENT_TYPE_CHOICES = [
        ('certificate', 'Land Certificate'), ('document', 'Supporting Document'),
        ('nft_metadata', 'NFT Metadata'), ('zkp_data', 'ZK Proof Data'),
        ('kyc_document', 'KYC Document'), ('audit_log', 'Audit Log'),
        ('encrypted_key', 'Encrypted Key'), ('other', 'Other'),
    ]

    cid = models.CharField(max_length=255, unique=True, db_index=True)
    cid_v1 = models.CharField(max_length=255, blank=True, db_index=True)
    content_type = models.CharField(max_length=20, choices=CONTENT_TYPE_CHOICES, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='uploading', db_index=True)
    file_name = models.CharField(max_length=255, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True)
    sha256_hash = models.CharField(max_length=64, db_index=True)
    is_encrypted = models.BooleanField(default=True)
    encryption_algorithm = models.CharField(max_length=50, blank=True)
    encryption_key_ref = models.CharField(max_length=255, blank=True, help_text='Reference to key in KMS, never raw key')
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    primary_node = models.ForeignKey(IPFSNode, on_delete=models.SET_NULL, null=True, blank=True, related_name='primary_records')
    pinned_nodes = models.ManyToManyField(IPFSNode, through='IPFSPin', blank=True)
    pin_count = models.PositiveIntegerField(default=0)
    access_count = models.PositiveIntegerField(default=0)
    last_accessed = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    tags = ArrayField(models.CharField(max_length=50), default=list)
    related_object_id = models.UUIDField(null=True, blank=True, db_index=True)
    related_object_type = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = 'ipfs_records'
        indexes = [
            models.Index(fields=['cid']),
            models.Index(fields=['content_type', 'status']),
            models.Index(fields=['sha256_hash']),
            models.Index(fields=['related_object_id']),
        ]


class IPFSPin(TimeStampedModel):
    record = models.ForeignKey(IPFSRecord, on_delete=models.CASCADE, related_name='pins')
    node = models.ForeignKey(IPFSNode, on_delete=models.CASCADE)
    pin_status = models.CharField(max_length=20, default='queued', choices=[('queued', 'Queued'), ('pinning', 'Pinning'), ('pinned', 'Pinned'), ('failed', 'Failed'), ('unpinned', 'Unpinned')])
    pinned_at = models.DateTimeField(null=True, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        db_table = 'ipfs_pins'
        unique_together = [('record', 'node')]


class IPFSAccessLog(TimeStampedModel):
    record = models.ForeignKey(IPFSRecord, on_delete=models.CASCADE, related_name='access_logs')
    accessed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    access_type = models.CharField(max_length=20, choices=[('read', 'Read'), ('download', 'Download'), ('verify', 'Verify'), ('share', 'Share')])
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    purpose = models.CharField(max_length=100, blank=True)
    is_authorized = models.BooleanField(default=True)

    class Meta:
        db_table = 'ipfs_access_logs'
        indexes = [models.Index(fields=['record', 'created_at']), models.Index(fields=['accessed_by'])]


# ─── ZERO-KNOWLEDGE PROOFS ──────────────────────────────────────────────────

class ZKPCircuit(TimeStampedModel):
    CIRCUIT_TYPE = [
        ('ownership', 'Ownership Proof'),
        ('identity', 'Identity Proof'),
        ('range', 'Range Proof (e.g., value threshold)'),
        ('membership', 'Set Membership'),
        ('transfer', 'Transfer Authorization'),
        ('kyc', 'KYC Compliance Proof'),
    ]

    name = models.CharField(max_length=100, unique=True)
    circuit_type = models.CharField(max_length=20, choices=CIRCUIT_TYPE)
    description = models.TextField(blank=True)
    version = models.CharField(max_length=20)
    proving_key_ipfs_cid = models.CharField(max_length=255, blank=True)
    verification_key_ipfs_cid = models.CharField(max_length=255, blank=True)
    verification_key_hash = models.CharField(max_length=64, blank=True)
    circuit_hash = models.CharField(max_length=64, blank=True)
    is_active = models.BooleanField(default=True)
    proof_system = models.CharField(max_length=30, default='Groth16', choices=[('Groth16', 'Groth16'), ('PLONK', 'PLONK'), ('STARK', 'STARK'), ('Marlin', 'Marlin')])
    max_constraints = models.PositiveBigIntegerField(null=True, blank=True)
    trusted_setup_ceremony = models.CharField(max_length=255, blank=True)
    on_chain_verifier = models.ForeignKey('blockchain.SmartContract', on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = 'zkp_circuits'
        app_label = 'zkp'


class ZKProof(TimeStampedModel):
    STATUS_CHOICES = [('generating', 'Generating'), ('generated', 'Generated'), ('verified', 'Verified'), ('invalid', 'Invalid'), ('expired', 'Expired')]

    circuit = models.ForeignKey(ZKPCircuit, on_delete=models.PROTECT, related_name='proofs')
    prover = models.ForeignKey(User, on_delete=models.PROTECT, related_name='zkproofs')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='generating', db_index=True)
    proof_data = models.JSONField(default=dict, help_text='The ZK proof bytes/structure')
    public_inputs = models.JSONField(default=list, help_text='Public inputs (non-private)')
    public_signals = models.JSONField(default=list)
    commitment = models.CharField(max_length=255, db_index=True)
    nullifier = models.CharField(max_length=255, unique=True, null=True, blank=True, db_index=True)
    proof_hash = models.CharField(max_length=64, db_index=True)
    generation_time_ms = models.PositiveIntegerField(null=True, blank=True)
    verification_time_ms = models.PositiveIntegerField(null=True, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_proofs')
    on_chain_tx = models.ForeignKey('blockchain.BlockchainTransaction', on_delete=models.SET_NULL, null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    purpose = models.CharField(max_length=100, blank=True)
    related_certificate_id = models.UUIDField(null=True, blank=True, db_index=True)
    related_transfer_id = models.UUIDField(null=True, blank=True)
    verifier_notes = models.TextField(blank=True)
    proof_ipfs_cid = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'zkp_proofs'
        app_label = 'zkp'
        indexes = [
            models.Index(fields=['commitment']),
            models.Index(fields=['nullifier']),
            models.Index(fields=['prover', 'status']),
            models.Index(fields=['related_certificate_id']),
        ]


class ZKPVerificationRequest(TimeStampedModel):
    STATUS_CHOICES = [('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('expired', 'Expired')]

    requester = models.ForeignKey(User, on_delete=models.PROTECT, related_name='zkp_requests_made')
    subject = models.ForeignKey(User, on_delete=models.PROTECT, related_name='zkp_requests_about')
    circuit = models.ForeignKey(ZKPCircuit, on_delete=models.PROTECT)
    proof = models.ForeignKey(ZKProof, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    purpose = models.CharField(max_length=255)
    challenge = models.CharField(max_length=255, unique=True)
    challenge_expires_at = models.DateTimeField()
    related_certificate_id = models.UUIDField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    class Meta:
        db_table = 'zkp_verification_requests'
        app_label = 'zkp'


# ─── AUDIT TRAIL ─────────────────────────────────────────────────────────────

class AuditLog(TimeStampedModel):
    ACTION_TYPES = [
        ('create', 'Create'), ('read', 'Read'), ('update', 'Update'), ('delete', 'Delete'),
        ('upload', 'Upload'), ('download', 'Download'), ('verify', 'Verify'),
        ('sign', 'Sign'), ('mint', 'Mint'), ('transfer', 'Transfer'),
        ('approve', 'Approve'), ('reject', 'Reject'), ('revoke', 'Revoke'),
        ('login', 'Login'), ('logout', 'Logout'), ('export', 'Export'),
        ('blockchain_submit', 'Blockchain Submit'), ('ipfs_pin', 'IPFS Pin'),
        ('zkp_generate', 'ZKP Generate'), ('zkp_verify', 'ZKP Verify'),
        ('mfa_verify', 'MFA Verify'), ('permission_check', 'Permission Check'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    action = models.CharField(max_length=30, choices=ACTION_TYPES, db_index=True)
    resource_type = models.CharField(max_length=100, db_index=True)
    resource_id = models.CharField(max_length=100, db_index=True)
    resource_label = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    user_agent = models.TextField(blank=True)
    session_id = models.CharField(max_length=255, blank=True)
    portal = models.CharField(max_length=30, blank=True)
    endpoint = models.CharField(max_length=500, blank=True)
    http_method = models.CharField(max_length=10, blank=True)
    request_body_hash = models.CharField(max_length=64, blank=True)
    response_status = models.PositiveIntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    before_state = models.JSONField(default=dict)
    after_state = models.JSONField(default=dict)
    changes = models.JSONField(default=dict)
    is_sensitive = models.BooleanField(default=False)
    is_success = models.BooleanField(default=True)
    error_message = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=100, blank=True, db_index=True)
    parent_audit_id = models.UUIDField(null=True, blank=True)
    blockchain_anchored = models.BooleanField(default=False)
    blockchain_anchor_tx = models.CharField(max_length=66, blank=True)
    ipfs_archived = models.BooleanField(default=False)
    ipfs_archive_cid = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'audit_logs'
        app_label = 'audit'
        indexes = [
            models.Index(fields=['user', 'action']),
            models.Index(fields=['resource_type', 'resource_id']),
            models.Index(fields=['created_at']),
            models.Index(fields=['ip_address']),
            models.Index(fields=['correlation_id']),
            models.Index(fields=['action', 'is_success']),
        ]


class AuditLogArchive(TimeStampedModel):
    """Compressed batch archive of audit logs."""
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    record_count = models.PositiveIntegerField()
    ipfs_cid = models.CharField(max_length=255, db_index=True)
    sha256_hash = models.CharField(max_length=64)
    blockchain_anchor_tx = models.CharField(max_length=66, blank=True)
    archived_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = 'audit_log_archives'
        app_label = 'audit'


# ─── COMPLIANCE ──────────────────────────────────────────────────────────────

class ComplianceRule(TimeStampedModel):
    RULE_CATEGORY = [
        ('aml', 'Anti-Money Laundering'),
        ('kyc', 'Know Your Customer'),
        ('sanctions', 'Sanctions'),
        ('reporting', 'Regulatory Reporting'),
        ('transaction_limit', 'Transaction Limit'),
        ('land_law', 'Land Law (UUPA)'),
        ('foreign_ownership', 'Foreign Ownership'),
        ('tax', 'Tax Compliance'),
        ('data_protection', 'Data Protection'),
    ]
    SEVERITY = [('info', 'Info'), ('warning', 'Warning'), ('error', 'Error'), ('critical', 'Critical'), ('blocking', 'Blocking')]

    code = models.CharField(max_length=50, unique=True, db_index=True)
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=30, choices=RULE_CATEGORY, db_index=True)
    severity = models.CharField(max_length=20, choices=SEVERITY, default='warning')
    description = models.TextField()
    rule_logic = models.TextField(help_text='Rule expression or reference to rule engine')
    parameters = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True)
    is_blocking = models.BooleanField(default=False)
    regulatory_reference = models.CharField(max_length=255, blank=True)
    effective_date = models.DateField()
    expiry_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'compliance_rules'
        app_label = 'compliance'


class ComplianceCheck(TimeStampedModel):
    STATUS_CHOICES = [('pending', 'Pending'), ('passed', 'Passed'), ('failed', 'Failed'), ('warning', 'Warning'), ('error', 'Error'), ('waived', 'Waived')]

    rule = models.ForeignKey(ComplianceRule, on_delete=models.PROTECT, related_name='checks')
    subject_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    subject_object_type = models.CharField(max_length=50, blank=True)
    subject_object_id = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    score = models.FloatField(default=0.0)
    details = models.JSONField(default=dict)
    findings = models.JSONField(default=list)
    is_automated = models.BooleanField(default=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='compliance_checks_done')
    waived_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='compliance_waivers')
    waiver_reason = models.TextField(blank=True)
    waiver_expires_at = models.DateTimeField(null=True, blank=True)
    remediation_required = models.BooleanField(default=False)
    remediation_deadline = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'compliance_checks'
        app_label = 'compliance'
        indexes = [
            models.Index(fields=['rule', 'status']),
            models.Index(fields=['subject_object_id']),
            models.Index(fields=['subject_user', 'status']),
        ]


class RegulatoryReport(TimeStampedModel):
    REPORT_TYPE = [
        ('STR', 'Suspicious Transaction Report'),
        ('CTR', 'Cash Transaction Report'),
        ('LTKL', 'Laporan Transaksi Keuangan Luar Negeri'),
        ('LTKT', 'Laporan Transaksi Keuangan Tunai'),
        ('annual', 'Annual Compliance Report'),
        ('quarterly', 'Quarterly Report'),
        ('bpn_monthly', 'BPN Monthly Report'),
    ]
    STATUS_CHOICES = [('draft', 'Draft'), ('review', 'Under Review'), ('submitted', 'Submitted'), ('acknowledged', 'Acknowledged'), ('rejected', 'Rejected')]

    report_number = models.CharField(max_length=50, unique=True, db_index=True)
    report_type = models.CharField(max_length=20, choices=REPORT_TYPE, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    reporting_entity = models.ForeignKey(User, on_delete=models.PROTECT, related_name='regulatory_reports')
    period_start = models.DateField()
    period_end = models.DateField()
    submission_deadline = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='submitted_reports')
    regulatory_body = models.CharField(max_length=100)
    report_data = models.JSONField(default=dict)
    report_ipfs_cid = models.CharField(max_length=255, blank=True)
    acknowledgement_reference = models.CharField(max_length=100, blank=True)
    submission_method = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'regulatory_reports'
        app_label = 'compliance'
        indexes = [models.Index(fields=['report_type', 'status']), models.Index(fields=['period_start', 'period_end'])]


# ─── FRAUD DETECTION ─────────────────────────────────────────────────────────

class FraudRule(TimeStampedModel):
    RULE_TYPE = [('velocity', 'Velocity Check'), ('amount', 'Amount Threshold'), ('pattern', 'Pattern Match'), ('ml_model', 'ML Model'), ('network', 'Network Analysis'), ('behavior', 'Behavior Analysis')]

    name = models.CharField(max_length=100, unique=True)
    rule_type = models.CharField(max_length=20, choices=RULE_TYPE)
    description = models.TextField()
    parameters = models.JSONField(default=dict)
    threshold_score = models.FloatField(default=75.0)
    is_active = models.BooleanField(default=True)
    triggers_alert = models.BooleanField(default=True)
    triggers_block = models.BooleanField(default=False)
    version = models.CharField(max_length=20, default='1.0')

    class Meta:
        db_table = 'fraud_rules'
        app_label = 'fraud_detection'


class FraudAlert(TimeStampedModel):
    ALERT_STATUS = [('open', 'Open'), ('investigating', 'Investigating'), ('confirmed_fraud', 'Confirmed Fraud'), ('false_positive', 'False Positive'), ('resolved', 'Resolved')]
    SEVERITY_CHOICES = [('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('critical', 'Critical')]

    alert_number = models.CharField(max_length=50, unique=True, db_index=True)
    rule = models.ForeignKey(FraudRule, on_delete=models.PROTECT, related_name='alerts')
    subject_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='fraud_alerts')
    status = models.CharField(max_length=30, choices=ALERT_STATUS, default='open', db_index=True)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, db_index=True)
    fraud_score = models.FloatField()
    evidence = models.JSONField(default=dict)
    related_transaction_id = models.UUIDField(null=True, blank=True, db_index=True)
    related_certificate_id = models.UUIDField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_fraud_alerts')
    investigated_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    actions_taken = ArrayField(models.CharField(max_length=100), default=list)
    false_positive_reason = models.TextField(blank=True)
    sar_filed = models.BooleanField(default=False)
    sar_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'fraud_alerts'
        app_label = 'fraud_detection'
        indexes = [
            models.Index(fields=['status', 'severity']),
            models.Index(fields=['subject_user']),
            models.Index(fields=['related_transaction_id']),
        ]


class FraudCase(TimeStampedModel):
    STATUS_CHOICES = [('open', 'Open'), ('investigating', 'Under Investigation'), ('escalated', 'Escalated'), ('law_enforcement', 'Referred to Law Enforcement'), ('closed', 'Closed')]

    case_number = models.CharField(max_length=50, unique=True, db_index=True)
    alerts = models.ManyToManyField(FraudAlert, related_name='fraud_cases')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='open')
    description = models.TextField()
    estimated_loss = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    assigned_investigator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='investigated_cases')
    opened_at = models.DateTimeField(default=__import__('django.utils.timezone', fromlist=['now']).now)
    closed_at = models.DateTimeField(null=True, blank=True)
    police_report_number = models.CharField(max_length=100, blank=True)
    evidence_ipfs_cids = ArrayField(models.CharField(max_length=255), default=list)
    resolution = models.TextField(blank=True)

    class Meta:
        db_table = 'fraud_cases'
        app_label = 'fraud_detection'


# ─── NOTARY MANAGEMENT ───────────────────────────────────────────────────────

class NotaryProfile(TimeStampedModel):
    STATUS_CHOICES = [('active', 'Active'), ('inactive', 'Inactive'), ('suspended', 'Suspended'), ('revoked', 'Revoked')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='notary_profile')
    license_number = models.CharField(max_length=100, unique=True, db_index=True)
    license_type = models.CharField(max_length=20, choices=[('notary', 'Notaris'), ('ppat', 'PPAT'), ('notary_ppat', 'Notaris & PPAT')])
    appointment_decree = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', db_index=True)
    practice_area = models.ForeignKey('certificates.Province', on_delete=models.PROTECT, null=True, blank=True)
    office_address = models.TextField(blank=True)
    office_phone = models.CharField(max_length=20, blank=True)
    office_name = models.CharField(max_length=255, blank=True)
    stamp_number = models.CharField(max_length=100, blank=True)
    association_membership = models.CharField(max_length=100, blank=True)
    license_start_date = models.DateField(null=True, blank=True)
    license_expiry_date = models.DateField(null=True, blank=True)
    total_deeds_issued = models.PositiveIntegerField(default=0)
    is_ppat = models.BooleanField(default=False)
    ppat_regions = models.ManyToManyField('certificates.Regency', blank=True)
    digital_stamp_ipfs_cid = models.CharField(max_length=255, blank=True)
    verified_by_ministry = models.BooleanField(default=False)

    class Meta:
        db_table = 'notary_profiles'
        app_label = 'notary'


class NotaryDeed(TimeStampedModel):
    DEED_TYPE = [
        ('jual_beli', 'Akta Jual Beli (AJB)'),
        ('hibah', 'Akta Hibah'),
        ('waris', 'Akta Keterangan Waris'),
        ('hak_tanggungan', 'Akta Hak Tanggungan (AHT)'),
        ('perjanjian', 'Akta Perjanjian'),
        ('kuasa', 'Akta Kuasa'),
        ('fidusia', 'Akta Fidusia'),
        ('pendirian_pt', 'Akta Pendirian PT'),
        ('risalah', 'Risalah Lelang'),
        ('other', 'Other'),
    ]
    STATUS_CHOICES = [('draft', 'Draft'), ('signed', 'Signed'), ('registered', 'Registered'), ('cancelled', 'Cancelled')]

    notary = models.ForeignKey(NotaryProfile, on_delete=models.PROTECT, related_name='deeds')
    deed_number = models.CharField(max_length=100, unique=True, db_index=True)
    deed_type = models.CharField(max_length=30, choices=DEED_TYPE)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', db_index=True)
    deed_date = models.DateField()
    parties = models.JSONField(default=list, help_text='List of party details')
    witnesses = models.JSONField(default=list)
    certificate = models.ForeignKey('certificates.LandCertificate', on_delete=models.SET_NULL, null=True, blank=True, related_name='deeds')
    transfer = models.ForeignKey('certificates.OwnershipTransfer', on_delete=models.SET_NULL, null=True, blank=True, related_name='notary_deed')
    deed_ipfs_cid = models.CharField(max_length=255, blank=True, db_index=True)
    deed_hash = models.CharField(max_length=64, blank=True)
    pqc_signature = models.TextField(blank=True)
    notary_stamp_hash = models.CharField(max_length=64, blank=True)
    blockchain_tx_hash = models.CharField(max_length=66, blank=True)
    signed_at = models.DateTimeField(null=True, blank=True)
    registered_at = models.DateTimeField(null=True, blank=True)
    registration_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    transaction_value = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    deed_fee = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'notary_deeds'
        app_label = 'notary'
        indexes = [
            models.Index(fields=['notary', 'deed_date']),
            models.Index(fields=['deed_number']),
            models.Index(fields=['certificate']),
        ]


class NotaryVerification(TimeStampedModel):
    STATUS_CHOICES = [('pending', 'Pending'), ('in_review', 'In Review'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('revision_required', 'Revision Required')]

    notary = models.ForeignKey(NotaryProfile, on_delete=models.PROTECT, related_name='verifications')
    certificate = models.ForeignKey('certificates.LandCertificate', on_delete=models.PROTECT, related_name='notary_verifications')
    transfer = models.ForeignKey('certificates.OwnershipTransfer', on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pending', db_index=True)
    verification_date = models.DateTimeField(default=__import__('django.utils.timezone', fromlist=['now']).now)
    checklist = models.JSONField(default=dict)
    findings = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    revision_notes = models.TextField(blank=True)
    pqc_approval_signature = models.TextField(blank=True)
    fee_charged = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'notary_verifications'
        app_label = 'notary'


# ─── BANK INTEGRATION ────────────────────────────────────────────────────────

class BankProfile(TimeStampedModel):
    BANK_TYPE = [('commercial', 'Commercial Bank'), ('sharia', 'Sharia Bank'), ('rural', 'Rural Bank/BPR'), ('development', 'Development Bank'), ('cooperative', 'Cooperative/Koperasi')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='bank_profile')
    bank_name = models.CharField(max_length=255)
    bank_code = models.CharField(max_length=10, unique=True, db_index=True)
    swift_code = models.CharField(max_length=11, blank=True)
    bank_type = models.CharField(max_length=20, choices=BANK_TYPE)
    ojk_license_number = models.CharField(max_length=100, blank=True)
    ojk_license_expiry = models.DateField(null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    head_office_address = models.TextField(blank=True)
    contact_person = models.CharField(max_length=255, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    api_webhook_url = models.URLField(blank=True)
    api_webhook_secret = models.CharField(max_length=255, blank=True)
    can_issue_mortgage = models.BooleanField(default=True)
    can_verify_ownership = models.BooleanField(default=True)
    max_mortgage_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = 'bank_profiles'
        app_label = 'bank'


class BankMortgageApplication(TimeStampedModel):
    STATUS_CHOICES = [
        ('draft', 'Draft'), ('submitted', 'Submitted'), ('under_review', 'Under Review'),
        ('property_valuation', 'Property Valuation'), ('credit_assessment', 'Credit Assessment'),
        ('approved', 'Approved'), ('rejected', 'Rejected'), ('disbursed', 'Disbursed'),
        ('cancelled', 'Cancelled'),
    ]

    application_number = models.CharField(max_length=50, unique=True, db_index=True)
    bank = models.ForeignKey(BankProfile, on_delete=models.PROTECT, related_name='mortgage_applications')
    applicant = models.ForeignKey(User, on_delete=models.PROTECT, related_name='mortgage_applications')
    certificate = models.ForeignKey('certificates.LandCertificate', on_delete=models.PROTECT, related_name='mortgage_applications')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='draft', db_index=True)
    requested_amount = models.DecimalField(max_digits=20, decimal_places=2)
    currency = models.CharField(max_length=3, default='IDR')
    purpose = models.CharField(max_length=255)
    tenor_months = models.PositiveIntegerField()
    interest_rate_requested = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    approved_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    approved_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    approved_tenor_months = models.PositiveIntegerField(null=True, blank=True)
    ltv_ratio = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    credit_score = models.PositiveIntegerField(null=True, blank=True)
    debt_to_income = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    collateral_value = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    appraisal_ipfs_cid = models.CharField(max_length=255, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    disbursed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    documents = models.JSONField(default=list)
    notes = models.TextField(blank=True)
    zkp_ownership_proof_id = models.UUIDField(null=True, blank=True)
    ownership_verified = models.BooleanField(default=False)
    ownership_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'bank_mortgage_applications'
        app_label = 'bank'
        indexes = [
            models.Index(fields=['bank', 'status']),
            models.Index(fields=['applicant', 'status']),
            models.Index(fields=['certificate']),
        ]


class BankOwnershipQuery(TimeStampedModel):
    """Banks querying ownership without full disclosure (via ZKP)."""
    bank = models.ForeignKey(BankProfile, on_delete=models.PROTECT, related_name='ownership_queries')
    queried_by = models.ForeignKey(User, on_delete=models.PROTECT)
    certificate = models.ForeignKey('certificates.LandCertificate', on_delete=models.PROTECT, related_name='bank_queries')
    query_purpose = models.CharField(max_length=255)
    zkp_used = models.BooleanField(default=True)
    zkp_proof = models.ForeignKey('zkp.ZKProof', on_delete=models.SET_NULL, null=True, blank=True)
    result = models.CharField(max_length=20, choices=[('owner_confirmed', 'Owner Confirmed'), ('not_owner', 'Not Owner'), ('encumbered', 'Encumbered'), ('error', 'Error')])
    disclosed_fields = ArrayField(models.CharField(max_length=50), default=list)
    query_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'bank_ownership_queries'
        app_label = 'bank'
        indexes = [models.Index(fields=['bank', 'created_at']), models.Index(fields=['certificate'])]


# ─── PROPERTY DEVELOPER ──────────────────────────────────────────────────────

class DeveloperProfile(TimeStampedModel):
    STATUS_CHOICES = [('active', 'Active'), ('inactive', 'Inactive'), ('suspended', 'Suspended')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='developer_profile')
    company_name = models.CharField(max_length=255)
    npwp = models.CharField(max_length=30, blank=True)
    siup_number = models.CharField(max_length=100, blank=True)
    tdp_number = models.CharField(max_length=100, blank=True)
    nib_company = models.CharField(max_length=100, blank=True)
    rei_membership = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    establishment_date = models.DateField(null=True, blank=True)
    director_name = models.CharField(max_length=255, blank=True)
    website = models.URLField(blank=True)
    business_address = models.TextField(blank=True)
    bank_account = models.JSONField(default=dict)
    escrow_account = models.JSONField(default=dict)
    credit_rating = models.CharField(max_length=10, blank=True)
    total_projects = models.PositiveIntegerField(default=0)
    active_projects = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'developer_profiles'
        app_label = 'property_dev'


class PropertyProject(TimeStampedModel):
    PROJECT_TYPE = [('perumahan', 'Perumahan'), ('apartemen', 'Apartemen'), ('ruko', 'Ruko/Komersial'), ('kavling', 'Kavling'), ('township', 'Township'), ('mixed', 'Mixed Use')]
    STATUS_CHOICES = [('planning', 'Planning'), ('approved', 'Approved'), ('under_construction', 'Under Construction'), ('completed', 'Completed'), ('sold_out', 'Sold Out'), ('cancelled', 'Cancelled')]

    developer = models.ForeignKey(DeveloperProfile, on_delete=models.PROTECT, related_name='projects')
    project_name = models.CharField(max_length=255, db_index=True)
    project_code = models.CharField(max_length=50, unique=True, db_index=True)
    project_type = models.CharField(max_length=20, choices=PROJECT_TYPE)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='planning', db_index=True)
    province = models.ForeignKey('certificates.Province', on_delete=models.PROTECT)
    regency = models.ForeignKey('certificates.Regency', on_delete=models.PROTECT)
    district = models.ForeignKey('certificates.District', on_delete=models.PROTECT)
    address = models.TextField()
    total_land_area_sqm = models.DecimalField(max_digits=15, decimal_places=2)
    total_units = models.PositiveIntegerField(default=0)
    available_units = models.PositiveIntegerField(default=0)
    sold_units = models.PositiveIntegerField(default=0)
    price_range_min = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    price_range_max = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='IDR')
    imb_number = models.CharField(max_length=100, blank=True)
    pbg_number = models.CharField(max_length=100, blank=True)
    site_plan_ipfs_cid = models.CharField(max_length=255, blank=True)
    master_certificate = models.ForeignKey('certificates.LandCertificate', on_delete=models.SET_NULL, null=True, blank=True, related_name='projects')
    start_date = models.DateField(null=True, blank=True)
    completion_date = models.DateField(null=True, blank=True)
    handover_date = models.DateField(null=True, blank=True)
    escrow_bank = models.ForeignKey(BankProfile, on_delete=models.SET_NULL, null=True, blank=True)
    marketing_ipfs_cids = ArrayField(models.CharField(max_length=255), default=list)

    class Meta:
        db_table = 'property_projects'
        app_label = 'property_dev'
        indexes = [
            models.Index(fields=['developer', 'status']),
            models.Index(fields=['project_code']),
        ]


class PropertyUnit(TimeStampedModel):
    UNIT_STATUS = [('available', 'Available'), ('reserved', 'Reserved'), ('sold', 'Sold'), ('transferred', 'Transferred'), ('blocked', 'Blocked')]

    project = models.ForeignKey(PropertyProject, on_delete=models.PROTECT, related_name='units')
    unit_number = models.CharField(max_length=50)
    block = models.CharField(max_length=20, blank=True)
    floor = models.PositiveIntegerField(null=True, blank=True)
    unit_type = models.CharField(max_length=50, blank=True)
    land_area_sqm = models.DecimalField(max_digits=10, decimal_places=2)
    building_area_sqm = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price = models.DecimalField(max_digits=20, decimal_places=2)
    status = models.CharField(max_length=20, choices=UNIT_STATUS, default='available', db_index=True)
    certificate = models.OneToOneField('certificates.LandCertificate', on_delete=models.SET_NULL, null=True, blank=True, related_name='property_unit')
    buyer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchased_units')
    reservation_date = models.DateField(null=True, blank=True)
    sale_date = models.DateField(null=True, blank=True)
    handover_date = models.DateField(null=True, blank=True)
    specifications = models.JSONField(default=dict)
    floor_plan_ipfs_cid = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'property_units'
        app_label = 'property_dev'
        unique_together = [('project', 'unit_number')]
        indexes = [models.Index(fields=['project', 'status']), models.Index(fields=['buyer'])]
