"""
Management command: seed_initial_data
Creates initial roles, permissions, ZKP circuits, blockchain networks,
compliance rules, and a superuser for BlackDeeds platform.
"""
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
import datetime

User = get_user_model()


class Command(BaseCommand):
    help = 'Seed BlackDeeds platform with initial data'

    def add_arguments(self, parser):
        parser.add_argument('--admin-email', default='admin@blackdeeds.id')
        parser.add_argument('--admin-password', default='BlackDeeds@Admin2024!')

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING('Seeding BlackDeeds initial data...'))
        self._create_permissions()
        self._create_roles()
        self._create_admin(**options)
        self._create_zkp_circuits()
        self._create_blockchain_networks()
        self._create_compliance_rules()
        self._create_ipfs_node()
        self._create_fraud_rules()
        self.stdout.write(self.style.SUCCESS('✅  Initial data seeded successfully.'))

    def _create_permissions(self):
        from apps.accounts.models import Permission
        perms = [
            # Certificates
            ('certificates.read', 'Read Certificates', 'certificate', 'read'),
            ('certificates.create', 'Create Certificates', 'certificate', 'create'),
            ('certificates.update', 'Update Certificates', 'certificate', 'update'),
            ('certificates.delete', 'Delete Certificates', 'certificate', 'delete'),
            ('certificates.verify', 'Verify Certificates', 'certificate', 'verify'),
            ('certificates.mint', 'Mint NFT', 'certificate', 'mint'),
            # Transfers
            ('transfers.initiate', 'Initiate Transfer', 'transfer', 'initiate'),
            ('transfers.approve', 'Approve Transfer', 'transfer', 'approve'),
            ('transfers.complete', 'Complete Transfer', 'transfer', 'complete'),
            # ZKP
            ('zkp.generate', 'Generate ZK Proof', 'zkp', 'generate'),
            ('zkp.verify', 'Verify ZK Proof', 'zkp', 'verify'),
            # KYC
            ('kyc.submit', 'Submit KYC', 'kyc', 'submit'),
            ('kyc.review', 'Review KYC', 'kyc', 'review'),
            ('kyc.approve', 'Approve KYC', 'kyc', 'approve'),
            # Notary
            ('notary.create_deed', 'Create Deed', 'deed', 'create'),
            ('notary.sign_deed', 'Sign Deed', 'deed', 'sign'),
            ('notary.verify_transfer', 'Verify Transfer', 'deed', 'verify'),
            # Bank
            ('bank.view_mortgage', 'View Mortgage', 'mortgage', 'read'),
            ('bank.create_mortgage', 'Create Mortgage', 'mortgage', 'create'),
            ('bank.verify_ownership', 'Verify Ownership', 'ownership', 'verify'),
            # Compliance
            ('compliance.read', 'Read Compliance', 'compliance', 'read'),
            ('compliance.manage', 'Manage Compliance', 'compliance', 'manage'),
            ('compliance.report', 'Submit Regulatory Reports', 'compliance', 'report'),
            # Audit
            ('audit.read', 'Read Audit Logs', 'audit', 'read'),
            ('audit.export', 'Export Audit Logs', 'audit', 'export'),
            # Fraud
            ('fraud.read', 'Read Fraud Alerts', 'fraud', 'read'),
            ('fraud.manage', 'Manage Fraud Cases', 'fraud', 'manage'),
            # Admin
            ('admin.users', 'Manage Users', 'users', 'manage'),
            ('admin.system', 'System Administration', 'system', 'admin'),
        ]
        created = 0
        for code, name, resource, action in perms:
            _, c = Permission.objects.get_or_create(
                code=code,
                defaults={'name': name, 'resource': resource, 'action': action, 'is_active': True}
            )
            if c:
                created += 1
        self.stdout.write(f'  Created {created} permissions')

    def _create_roles(self):
        from apps.accounts.models import Role, Permission, RolePermission
        role_defs = [
            {
                'name': 'notary_basic', 'display_name': 'Notaris/PPAT', 'portal': 'notary', 'level': 2,
                'permissions': ['certificates.read', 'certificates.create', 'certificates.verify', 'certificates.mint',
                                'transfers.approve', 'transfers.complete', 'notary.create_deed', 'notary.sign_deed',
                                'notary.verify_transfer', 'zkp.verify', 'audit.read'],
            },
            {
                'name': 'property_developer', 'display_name': 'Developer Properti', 'portal': 'property_dev', 'level': 2,
                'permissions': ['certificates.read', 'certificates.create', 'certificates.mint', 'transfers.initiate',
                                'zkp.generate', 'audit.read'],
            },
            {
                'name': 'land_owner_basic', 'display_name': 'Pemilik Tanah', 'portal': 'land_owner', 'level': 1,
                'permissions': ['certificates.read', 'transfers.initiate', 'zkp.generate', 'kyc.submit'],
            },
            {
                'name': 'bank_officer', 'display_name': 'Bank/Lembaga Keuangan', 'portal': 'bank', 'level': 2,
                'permissions': ['certificates.read', 'bank.view_mortgage', 'bank.create_mortgage',
                                'bank.verify_ownership', 'zkp.verify', 'audit.read'],
            },
            {
                'name': 'compliance_officer', 'display_name': 'Compliance Officer', 'portal': 'admin', 'level': 3,
                'permissions': ['compliance.read', 'compliance.manage', 'compliance.report',
                                'kyc.review', 'kyc.approve', 'audit.read', 'audit.export',
                                'fraud.read', 'fraud.manage'],
            },
            {
                'name': 'system_admin', 'display_name': 'System Administrator', 'portal': 'admin', 'level': 10,
                'permissions': ['admin.users', 'admin.system', 'audit.read', 'audit.export',
                                'compliance.manage', 'fraud.manage'],
            },
        ]
        created_roles = 0
        for rd in role_defs:
            perm_codes = rd.pop('permissions')
            role, created = Role.objects.get_or_create(name=rd['name'], defaults={**rd, 'is_active': True})
            if created:
                created_roles += 1
            for perm_code in perm_codes:
                try:
                    perm = Permission.objects.get(code=perm_code)
                    RolePermission.objects.get_or_create(role=role, permission=perm)
                except Permission.DoesNotExist:
                    pass
        self.stdout.write(f'  Created {created_roles} roles')

    def _create_admin(self, **options):
        email = options['admin_email']
        password = options['admin_password']
        if not User.objects.filter(email=email).exists():
            admin = User.objects.create_superuser(
                email=email, username='admin',
                password=password,
                user_type='admin',
                first_name='System', last_name='Administrator',
                status='active', kyc_verified=True, kyc_level=3,
                is_mfa_enabled=False, mfa_required=False,
            )
            from apps.accounts.models import UserProfile
            UserProfile.objects.get_or_create(user=admin)
            self.stdout.write(f'  Created admin user: {email}')
        else:
            self.stdout.write(f'  Admin user already exists: {email}')

    def _create_zkp_circuits(self):
        from apps.blockchain.models import ZKPCircuit
        circuits = [
            {'name': 'ownership_groth16', 'circuit_type': 'ownership', 'description': 'Prove land certificate ownership without revealing PII', 'version': '1.0.0', 'proof_system': 'Groth16'},
            {'name': 'identity_groth16', 'circuit_type': 'identity', 'description': 'Prove identity attributes (age, citizenship) without full disclosure', 'version': '1.0.0', 'proof_system': 'Groth16'},
            {'name': 'transfer_auth_plonk', 'circuit_type': 'transfer', 'description': 'Authorize ownership transfer with ZK proof', 'version': '1.0.0', 'proof_system': 'PLONK'},
            {'name': 'kyc_membership', 'circuit_type': 'kyc', 'description': 'Prove KYC compliance without revealing documents', 'version': '1.0.0', 'proof_system': 'Groth16'},
            {'name': 'range_proof_value', 'circuit_type': 'range', 'description': 'Prove land value is above threshold without revealing exact value', 'version': '1.0.0', 'proof_system': 'Groth16'},
        ]
        created = 0
        for c in circuits:
            _, created_bool = ZKPCircuit.objects.get_or_create(name=c['name'], defaults={**c, 'is_active': True})
            if created_bool:
                created += 1
        self.stdout.write(f'  Created {created} ZKP circuits')

    def _create_blockchain_networks(self):
        from apps.blockchain.models import BlockchainNetwork
        networks = [
            {'name': 'ethereum', 'display_name': 'Ethereum Mainnet', 'chain_id': 1, 'network_type': 'mainnet', 'consensus': 'pos', 'rpc_url': 'http://localhost:8545', 'native_currency': 'ETH', 'block_time_seconds': 12.0, 'confirmations_required': 12},
            {'name': 'polygon', 'display_name': 'Polygon (Matic)', 'chain_id': 137, 'network_type': 'mainnet', 'consensus': 'pos', 'rpc_url': 'http://localhost:8546', 'native_currency': 'MATIC', 'block_time_seconds': 2.0, 'confirmations_required': 64},
            {'name': 'custom', 'display_name': 'BlackDeeds Custom Chain', 'chain_id': 31337, 'network_type': 'private', 'consensus': 'poa', 'rpc_url': 'http://localhost:8547', 'native_currency': 'BDT', 'block_time_seconds': 3.0, 'confirmations_required': 3, 'is_default': True},
        ]
        created = 0
        for n in networks:
            _, c = BlockchainNetwork.objects.get_or_create(name=n['name'], defaults={**n, 'is_active': True})
            if c:
                created += 1
        self.stdout.write(f'  Created {created} blockchain networks')

    def _create_compliance_rules(self):
        from apps.blockchain.models import ComplianceRule
        rules = [
            {'code': 'AML-001', 'name': 'High Value Transaction Report', 'category': 'aml', 'severity': 'critical', 'description': 'Transactions above Rp 500 juta require additional AML screening', 'parameters': {'max_amount': 500_000_000}, 'is_blocking': False, 'regulatory_reference': 'UU No.8 Tahun 2010 tentang Pencegahan TPPU', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'KYC-001', 'name': 'KYC Verification Required', 'category': 'kyc', 'severity': 'blocking', 'description': 'All parties must complete at least KYC Level 1 before transfer', 'parameters': {'min_kyc_level': 1}, 'is_blocking': True, 'regulatory_reference': 'POJK No.12 Tahun 2017', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'KYC-002', 'name': 'Enhanced KYC for High Value', 'category': 'kyc', 'severity': 'error', 'description': 'Transactions above Rp 2 milyar require KYC Level 2', 'parameters': {'min_kyc_level': 2, 'threshold_amount': 2_000_000_000}, 'is_blocking': False, 'regulatory_reference': 'POJK No.12 Tahun 2017', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'LAND-001', 'name': 'Foreign Ownership Restriction', 'category': 'foreign_ownership', 'severity': 'blocking', 'description': 'Foreign nationals cannot hold SHM directly (PP No.18 Tahun 2021)', 'parameters': {'allowed_certificate_types': ['SHGB', 'SHP'], 'foreign_nationals_restricted_types': ['SHM']}, 'is_blocking': True, 'regulatory_reference': 'PP No.18 Tahun 2021, UUPA 1960', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'TX-001', 'name': 'Transaction Limit - Individual', 'category': 'transaction_limit', 'severity': 'error', 'description': 'Individual land owners maximum single transfer Rp 100 milyar', 'parameters': {'max_amount': 100_000_000_000, 'user_type': 'land_owner'}, 'is_blocking': False, 'regulatory_reference': 'Internal Policy', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'SAR-001', 'name': 'Suspicious Activity Pattern', 'category': 'aml', 'severity': 'high', 'description': 'Multiple transfers of same property within 30 days triggers SAR review', 'parameters': {'max_transfers_30d': 2}, 'is_blocking': False, 'regulatory_reference': 'UU No.8 Tahun 2010', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'TAX-001', 'name': 'BPHTB Verification Required', 'category': 'tax', 'severity': 'blocking', 'description': 'BPHTB payment must be verified before transfer completion', 'parameters': {}, 'is_blocking': True, 'regulatory_reference': 'UU No.28 Tahun 2009', 'effective_date': datetime.date(2024, 1, 1)},
            {'code': 'DATA-001', 'name': 'Data Retention Policy', 'category': 'data_protection', 'severity': 'warning', 'description': 'All land transaction data retained for minimum 10 years', 'parameters': {'retention_years': 10}, 'is_blocking': False, 'regulatory_reference': 'PP No.71 Tahun 2019', 'effective_date': datetime.date(2024, 1, 1)},
        ]
        created = 0
        for r in rules:
            _, c = ComplianceRule.objects.get_or_create(code=r['code'], defaults={**r, 'is_active': True})
            if c:
                created += 1
        self.stdout.write(f'  Created {created} compliance rules')

    def _create_ipfs_node(self):
        from apps.blockchain.models import IPFSNode
        node, created = IPFSNode.objects.get_or_create(
            name='primary-ipfs',
            defaults={
                'api_url': 'http://127.0.0.1:5001',
                'gateway_url': 'http://127.0.0.1:8080',
                'is_active': True,
                'is_primary': True,
            }
        )
        if created:
            self.stdout.write('  Created primary IPFS node')

    def _create_fraud_rules(self):
        from apps.blockchain.models import FraudRule
        rules = [
            {'name': 'login_velocity', 'rule_type': 'velocity', 'description': 'Too many logins from single user/IP', 'parameters': {'max_logins_1h': 10, 'max_ip_logins_1h': 20}, 'threshold_score': 60.0},
            {'name': 'suspicious_transfer', 'rule_type': 'pattern', 'description': 'Suspicious ownership transfer pattern', 'parameters': {'check_new_accounts': True, 'check_kyc': True, 'check_multiple_same_day': True}, 'threshold_score': 50.0},
            {'name': 'high_value_new_account', 'rule_type': 'amount', 'description': 'High-value transaction from newly created account', 'parameters': {'account_age_days': 30, 'amount_threshold': 1_000_000_000}, 'threshold_score': 70.0},
            {'name': 'rapid_ownership_chain', 'rule_type': 'pattern', 'description': 'Same property transferred multiple times rapidly', 'parameters': {'max_transfers_30d': 3}, 'threshold_score': 80.0, 'triggers_block': True},
        ]
        created = 0
        for r in rules:
            _, c = FraudRule.objects.get_or_create(name=r['name'], defaults={**r, 'is_active': True, 'triggers_alert': True})
            if c:
                created += 1
        self.stdout.write(f'  Created {created} fraud detection rules')
