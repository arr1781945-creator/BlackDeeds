"""
Initial migration helper - creates all app tables in correct order.
Run: python manage.py migrate
"""
# This file documents the migration order.
# All models are defined and Django will auto-generate migrations.
#
# Migration order (dependency graph):
# 1. accounts (User, Role, Permission, MFA, KYC, PQC)
# 2. certificates (Province→Regency→District→Village→LandParcel→LandCertificate)
# 3. blockchain (BlockchainNetwork→SmartContract→BlockchainTransaction, IPFS, ZKP, Audit, Compliance, Fraud)
# 4. notary (NotaryProfile→NotaryDeed)
# 5. bank (BankProfile→BankMortgageApplication)
# 6. property_dev (DeveloperProfile→PropertyProject→PropertyUnit)
#
# Run migrations:
#   python manage.py makemigrations accounts
#   python manage.py makemigrations certificates
#   python manage.py makemigrations blockchain
#   python manage.py makemigrations audit
#   python manage.py makemigrations zkp
#   python manage.py makemigrations ipfs_storage
#   python manage.py makemigrations compliance
#   python manage.py makemigrations fraud_detection
#   python manage.py makemigrations notary
#   python manage.py makemigrations bank
#   python manage.py makemigrations property_dev
#   python manage.py makemigrations land_owner
#   python manage.py migrate
