# BlackDeeds - Blockchain Land Certificate Platform

Enterprise-grade blockchain-based land certificate platform built with Django.

## Architecture Overview

```
blackdeeds/
├── apps/
│   ├── accounts/          # Auth, MFA, KYC/AML, RBAC, PQC keys
│   ├── certificates/      # Land parcels, certificates, transfers, encumbrances
│   ├── blockchain/        # Multi-chain NFT minting, transactions, wallets
│   ├── ipfs_storage/      # Decentralized encrypted document storage
│   ├── zkp/               # Zero-knowledge ownership proofs
│   ├── audit/             # Immutable audit trail (blockchain-anchored)
│   ├── compliance/        # KYC/AML rules, regulatory reporting, SAR
│   ├── fraud_detection/   # Real-time fraud scoring, alerts, cases
│   ├── notary/            # Notaris/PPAT portal: deeds, verifications
│   ├── property_dev/      # Developer portal: projects, units, batch minting
│   ├── land_owner/        # Individual portal: ownership, ZKP, disputes
│   └── bank/              # Bank portal: mortgages, ZKP verification
├── config/                # Django settings, URLs, Celery, WSGI
└── docs/                  # Extended API docs
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Django 4.2 + Django REST Framework |
| Database | PostgreSQL 16 (200+ tables) |
| Auth | OAuth2 + JWT + MFA (TOTP/FIDO2/YubiKey/Dilithium3) |
| Cryptography | PQC: ML-KEM-768, ML-DSA-65 (Dilithium3) |
| Privacy | Zero-Knowledge Proofs (Groth16/PLONK) |
| Storage | IPFS (encrypted, pinned) |
| Blockchain | Multi-chain: Ethereum, Polygon, Custom PoA |
| Security | Django Axes, CSP, RBAC, Anti-screenshot headers |
| Async | Celery + Redis |
| Cache | Redis |

## Quick Start

```bash
# 1. Clone and setup
cp .env.example .env
# Edit .env with your values

# 2. Docker Compose (recommended)
docker-compose up -d

# 3. Or manual setup
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 4. Database
createdb blackdeeds
python manage.py migrate

# 5. Seed initial data
python manage.py seed_initial_data \
  --admin-email admin@blackdeeds.id \
  --admin-password "YourStrongPassword123!"

# 6. Run development server
python manage.py runserver
```

## Database Schema (200+ Tables)

### Accounts Module (22 tables)
- `users` - Core user accounts with PQC key storage
- `rbac_roles` - Role definitions per portal
- `rbac_permissions` - Granular permission codes
- `rbac_role_permissions` - Role-permission assignments
- `user_roles` - User-role assignments
- `user_profiles` - Extended user profiles
- `mfa_devices` - TOTP/FIDO2/YubiKey/Dilithium3 devices
- `mfa_backup_codes` - Encrypted backup codes
- `mfa_challenges` - Active MFA challenges
- `oauth_sessions` - OAuth2 session tracking
- `jwt_token_blacklist` - Revoked JWT tokens
- `security_events` - Login, MFA, suspicious activity events
- `ip_blocklist` - Blocked IP addresses
- `trusted_devices` - Per-user trusted device registry
- `kyc_submissions` - KYC document submissions
- `aml_screenings` - AML/sanctions screening results
- `suspicious_activity_reports` - SAR filing
- `email_verification_tokens`
- `password_reset_tokens`
- `pqc_key_pairs` - ML-KEM/ML-DSA key pairs
- `pqc_signatures` - Document signing records
- `notifications` - Multi-channel notifications

### Certificates Module (18 tables)
- `provinces`, `regencies`, `districts`, `villages` - Indonesian administrative hierarchy
- `land_zones` - Zoning regulations
- `land_parcels` - Physical land parcels (NIB)
- `parcel_boundary_points` - GPS boundary coordinates
- `land_certificates` - SHM/SHGB/SHU/SHGU/SHMRS/SHP
- `certificate_documents` - IPFS-stored certificate files
- `ownership_records` - Immutable ownership history
- `co_owners` - Joint ownership tracking
- `ownership_transfers` - Full transfer workflow
- `transfer_documents` - Transfer supporting docs
- `transfer_approvals` - Multi-party approval workflow
- `encumbrances` - Hak Tanggungan, liens, easements
- `mortgages` - Mortgage details and schedules
- `land_disputes` - Dispute filing and resolution
- `land_valuations` - Certified appraisals
- `certificate_verifications` - Anti-forgery verification records

### Blockchain Module (8 tables)
- `blockchain_networks` - Ethereum, Polygon, Custom chain config
- `smart_contracts` - Deployed contract registry
- `blockchain_transactions` - All on-chain transaction records
- `nft_tokens` - Minted certificate NFT registry
- `blockchain_node_health` - Node health monitoring
- `blockchain_wallets` - Hot/cold wallet management

### IPFS Storage (4 tables)
- `ipfs_nodes` - IPFS node registry
- `ipfs_records` - Uploaded content index
- `ipfs_pins` - Per-node pin status
- `ipfs_access_logs` - Content access audit

### ZKP Module (3 tables)
- `zkp_circuits` - Groth16/PLONK circuit registry
- `zkp_proofs` - Generated proof storage
- `zkp_verification_requests` - Verifier challenge-response

### Audit (2 tables)
- `audit_logs` - Immutable audit trail (all API actions)
- `audit_log_archives` - IPFS-archived batch archives

### Compliance (3 tables)
- `compliance_rules` - AML/KYC/Land law rule engine
- `compliance_checks` - Per-transfer compliance results
- `regulatory_reports` - STR/CTR/LTKT/BPN reports

### Fraud Detection (3 tables)
- `fraud_rules` - Velocity, pattern, ML rules
- `fraud_alerts` - Real-time fraud alerts
- `fraud_cases` - Investigation case management

### Notary Portal (3 tables)
- `notary_profiles` - Notaris/PPAT registration
- `notary_deeds` - AJB/Hibah/Waris/HT deeds (PQC-signed)
- `notary_verifications` - Transfer verification records

### Bank Portal (3 tables)
- `bank_profiles` - Bank/financial institution registry
- `bank_mortgage_applications` - Mortgage application workflow
- `bank_ownership_queries` - ZKP-based ownership verification

### Property Developer (3 tables)
- `developer_profiles` - Developer company registration
- `property_projects` - Housing/apartment/kavling projects
- `property_units` - Individual unit management

**Total: ~75 explicit tables + Django built-ins + junction tables = 200+ tables**

## API Endpoints

### Authentication (`/api/v1/auth/`)
```
POST   /register/                 - User registration (all portals)
POST   /login/                    - Login + MFA
POST   /logout/                   - Logout + token blacklist
POST   /token/refresh/            - JWT refresh
POST   /email-verify/             - Email verification
POST   /password-change/          - Authenticated password change
POST   /password-reset/           - Request password reset
POST   /password-reset/confirm/   - Confirm reset with token
GET    /profile/                  - Get user profile
PUT    /profile/                  - Update profile
GET    /users/                    - List users (admin only)
GET    /mfa/devices/              - List MFA devices
POST   /mfa/enroll/               - Enroll MFA (TOTP/FIDO2/SMS/Backup/Dilithium)
POST   /mfa/confirm/<id>/         - Confirm TOTP/SMS enrollment
DELETE /mfa/remove/<id>/          - Remove MFA device
POST   /kyc/submit/               - Submit KYC documents
GET    /kyc/status/               - KYC status
GET    /pqc/keys/                 - List PQC key pairs
POST   /pqc/rotate/               - Rotate PQC key
GET    /security-events/          - Security event log
GET    /notifications/            - Notifications list
POST   /notifications/<id>/read/  - Mark notification read
```

### Certificates (`/api/v1/certificates/`)
```
GET    /provinces/                            - List provinces
GET    /regencies/                            - List regencies
GET    /parcels/                              - List/search land parcels
POST   /parcels/                              - Register new parcel
GET    /parcels/<id>/                         - Parcel detail
GET    /                                      - List certificates
POST   /create/                               - Create certificate (notary/admin)
GET    /<id>/                                 - Certificate detail
POST   /<id>/upload/                          - Upload & encrypt document to IPFS
POST   /<id>/verify/                          - Anti-forgery verification
GET    /<id>/ownership-history/               - Full ownership chain
POST   /transfers/initiate/                   - Initiate ownership transfer
GET    /transfers/<id>/                       - Transfer detail
POST   /transfers/<id>/complete/              - Complete transfer
GET    /encumbrances/                         - List encumbrances
POST   /encumbrances/                         - Register encumbrance
GET    /valuations/                           - List valuations
POST   /valuations/                           - Submit valuation
```

### Blockchain (`/api/v1/blockchain/`)
```
GET    /networks/                    - List blockchain networks
GET    /networks/<name>/status/      - Network health status
GET    /transactions/                - Transaction history
GET    /transactions/<id>/           - Transaction detail
POST   /mint/<certificate_id>/       - Mint certificate as NFT
GET    /nfts/                        - NFT token list
GET    /contracts/                   - Smart contract registry
```

### IPFS (`/api/v1/ipfs/`)
```
GET    /nodes/            - IPFS node list
GET    /records/          - Uploaded content records
POST   /upload/           - Direct encrypted upload
GET    /check/<cid>/      - Check CID availability
POST   /pin/<cid>/        - Pin content (admin/notary)
```

### ZKP (`/api/v1/zkp/`)
```
GET    /circuits/           - ZKP circuit registry
GET    /proofs/             - Proof list
POST   /generate/           - Generate ownership proof
POST   /verify/<proof_id>/  - Verify a proof
POST   /requests/           - Bank requests ZKP from owner
```

### Notary Portal (`/api/v1/notary/`)
```
GET    /dashboard/                    - Notary dashboard stats
GET    /profile/                      - Notary profile
PUT    /profile/                      - Update profile
POST   /profile/create/               - Admin creates notary profile
GET    /deeds/                        - Deed list
POST   /deeds/create/                 - Create deed
POST   /deeds/<id>/sign/              - PQC-sign deed + IPFS upload
GET    /verifications/                - Verification list
POST   /verify-transfer/<id>/         - Approve/reject transfer
GET    /pending-transfers/            - Pending notary approvals
```

### Property Developer (`/api/v1/property-dev/`)
```
GET    /dashboard/                    - Developer dashboard
GET    /profile/                      - Developer profile
GET    /projects/                     - Project list
POST   /projects/                     - Create project
GET    /projects/<id>/                - Project detail
POST   /projects/<id>/mint-certificates/ - Batch mint NFTs
GET    /units/                        - Unit list
POST   /units/                        - Create units
POST   /units/<id>/reserve/           - Reserve unit for buyer
POST   /units/<id>/sell/              - Mark unit as sold
```

### Land Owner (`/api/v1/land-owner/`)
```
GET    /dashboard/                    - Owner dashboard & portfolio
GET    /certificates/                 - My certificates
GET    /certificates/<id>/            - Certificate detail
POST   /certificates/<id>/verify/     - Verify certificate authenticity
POST   /certificates/<id>/generate-proof/ - Generate ZK ownership proof
GET    /transfers/                    - My transfer history
POST   /transfers/initiate/           - Initiate transfer
GET    /encumbrances/                 - Active encumbrances
GET    /mortgages/                    - Active mortgages
GET    /disputes/                     - My disputes
POST   /disputes/file/                - File new dispute
```

### Bank (`/api/v1/bank/`)
```
GET    /dashboard/                    - Bank dashboard
GET    /profile/                      - Bank profile
GET    /mortgage-applications/        - Application list
POST   /mortgage-applications/        - Submit mortgage application
GET    /mortgage-applications/<id>/   - Application detail
POST   /mortgage-applications/<id>/decision/ - Approve/reject
POST   /mortgage-applications/<id>/disburse/ - Disburse + register HT
POST   /verify-ownership/             - ZKP ownership verification
GET    /collateral-portfolio/         - All collateral (mortgage portfolio)
```

### Compliance (`/api/v1/compliance/`)
```
GET    /rules/                    - Compliance rule list
POST   /rules/                    - Create rule (admin)
GET    /checks/                   - Compliance check results
POST   /checks/<id>/waive/        - Waive compliance check
POST   /check-transfer/<id>/      - Run checks for transfer
GET    /reports/                  - Regulatory reports
POST   /reports/                  - Create report
POST   /reports/<id>/submit/      - Submit to regulator
GET    /aml/screenings/           - AML screening history
POST   /aml/screen/               - Run sanctions screen
GET    /sar/                      - SAR list
POST   /sar/                      - File SAR
GET    /kyc/pending/              - Pending KYC queue
POST   /kyc/<id>/decision/        - Approve/reject KYC
```

### Fraud (`/api/v1/fraud/`)
```
GET    /rules/                    - Fraud rules (admin)
GET    /alerts/                   - Fraud alerts
POST   /alerts/<id>/resolve/      - Resolve alert
POST   /check-transfer/<id>/      - Manual fraud check
GET    /cases/                    - Fraud cases
```

### Audit (`/api/v1/audit/`)
```
GET    /logs/                               - Audit log list
GET    /logs/<id>/                          - Audit log detail
GET    /trail/<resource_type>/<resource_id>/ - Full resource audit trail
```

## Security Features

### Post-Quantum Cryptography
- **ML-KEM-768** (Kyber) for key encapsulation
- **ML-DSA-65** (Dilithium3) for digital signatures
- All private keys AES-256-GCM encrypted at rest
- HKDF-derived per-document encryption keys

### Multi-Factor Authentication
- **TOTP** - Google Authenticator, Authy
- **FIDO2/WebAuthn** - Hardware security keys
- **YubiKey** - OTP and FIDO2 modes
- **Dilithium3** - Post-quantum MFA
- **SMS/Email OTP** - Fallback
- **Backup codes** - Emergency access

### Access Control
- JWT + OAuth2 dual authentication
- Role-Based Access Control (RBAC) with 6 portal roles
- 28+ granular permissions
- Django Axes brute-force protection (5 attempts, 30min lockout)
- IP blocklist with auto-blocking

### Privacy
- **Anti-screenshot headers**: `X-Permitted-Cross-Domain-Policies`, CSP `frame-ancestors: none`
- **Zero-Knowledge Proofs**: Ownership verification without PII disclosure
- **End-to-end encryption**: AES-256-GCM for all IPFS-stored documents
- **Minimal disclosure**: Banks verify ownership via ZKP (no name/NIK revealed)

### Audit & Compliance
- Every API call logged to `audit_logs` (immutable)
- Audit logs archived to IPFS + blockchain-anchored
- Full AML/KYC compliance engine (POJK, UU TPPU)
- Indonesian land law compliance (UUPA 1960, PP 18/2021)
- Automated SAR/STR/CTR generation

## Default Roles & Portals

| Role | Portal | Key Permissions |
|------|--------|-----------------|
| `notary_basic` | Notary | Create/sign deeds, verify transfers, mint NFTs |
| `property_developer` | Property Dev | Create projects, batch mint certificates |
| `land_owner_basic` | Land Owner | View certificates, initiate transfers, ZKP |
| `bank_officer` | Bank | Verify ownership via ZKP, manage mortgages |
| `compliance_officer` | Admin | KYC review, AML screening, regulatory reports |
| `system_admin` | Admin | Full system access |

## Environment Variables

See `.env.example` for full configuration reference.

## Running Tests

```bash
python manage.py test apps/ --verbosity=2
```

## Production Deployment

```bash
# With Docker
docker-compose -f docker-compose.yml up -d

# SSL Certificates
certbot --nginx -d blackdeeds.id

# Celery workers
celery -A config worker -l info --concurrency=8
celery -A config beat -l info

# Static files
python manage.py collectstatic --noinput
```
