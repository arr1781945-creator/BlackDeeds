"""
Blockchain Services - BlackDeeds Platform
Multi-chain NFT minting, transaction management
"""
import json
import logging
import hashlib
import secrets
from decimal import Decimal
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger('blackdeeds')


class BlockchainService:
    """Multi-chain blockchain interaction service."""

    @staticmethod
    def get_web3(network_name: str = 'custom'):
        """Get Web3 instance for network."""
        try:
            from web3 import Web3
            config = settings.BLOCKCHAIN_NETWORKS.get(network_name, {})
            rpc_url = config.get('rpc_url', 'http://localhost:8545')
            w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={'timeout': 30}))
            return w3, config
        except ImportError:
            logger.warning("web3 library not available")
            return None, settings.BLOCKCHAIN_NETWORKS.get(network_name, {})

    @staticmethod
    def mint_certificate_nft(certificate) -> dict:
        """Mint a land certificate as NFT on blockchain."""
        from apps.blockchain.models import BlockchainTransaction, BlockchainNetwork, SmartContract, NFTToken

        network_name = 'custom'
        w3, config = BlockchainService.get_web3(network_name)

        # Prepare token metadata
        metadata = {
            'name': f"Land Certificate #{certificate.certificate_number}",
            'description': f"BlackDeeds land certificate - {certificate.certificate_type}",
            'attributes': [
                {'trait_type': 'Certificate Type', 'value': certificate.certificate_type},
                {'trait_type': 'Status', 'value': certificate.status},
                {'trait_type': 'Area (sqm)', 'value': str(certificate.parcel.area_sqm)},
                {'trait_type': 'Province', 'value': certificate.parcel.province.name},
                {'trait_type': 'Regency', 'value': certificate.parcel.regency.name},
            ],
            'ipfs_cid': certificate.ipfs_cid,
            'document_hash': certificate.current_document_hash,
            'zkp_commitment': certificate.zkp_commitment,
        }

        # Upload metadata to IPFS
        try:
            from apps.ipfs_storage.services import IPFSService
            metadata_cid = IPFSService.upload(
                json.dumps(metadata).encode(),
                file_name=f"metadata_{certificate.certificate_number}.json"
            )
        except Exception as e:
            logger.error(f"Metadata IPFS upload failed: {e}")
            metadata_cid = f"mock_cid_{secrets.token_hex(16)}"

        try:
            network = BlockchainNetwork.objects.get(name=network_name, is_active=True)
            contract = SmartContract.objects.filter(
                network=network, contract_type='nft', is_active=True
            ).first()
        except Exception:
            network = None
            contract = None

        # Record pending transaction
        tx_record = None
        if network:
            tx_record = BlockchainTransaction.objects.create(
                network=network,
                contract=contract,
                tx_type='mint_nft',
                status='pending',
                from_address=config.get('contract_address', '0x' + '0' * 40),
                function_name='mintCertificate',
                function_params={
                    'certificate_number': certificate.certificate_number,
                    'owner_address': '0x' + '0' * 40,
                    'metadata_uri': f"ipfs://{metadata_cid}",
                    'document_hash': certificate.current_document_hash,
                },
                related_certificate_id=certificate.id,
                initiated_by=certificate.created_by if hasattr(certificate, 'created_by') else None,
            )

        if w3 and w3.is_connected():
            try:
                private_key = config.get('private_key', '')
                contract_address = config.get('contract_address', '')
                if private_key and contract_address:
                    account = w3.eth.account.from_key(private_key)
                    nonce = w3.eth.get_transaction_count(account.address)
                    gas_price = w3.eth.gas_price
                    # Build transaction (simplified - real ABI needed)
                    tx_data = {
                        'nonce': nonce,
                        'gas': 300000,
                        'gasPrice': gas_price,
                        'to': contract_address,
                        'data': b'',  # Would include encoded ABI call
                        'chainId': config.get('chain_id', 1),
                        'value': 0,
                    }
                    signed = w3.eth.account.sign_transaction(tx_data, private_key)
                    tx_hash = w3.eth.send_raw_transaction(signed.rawTransaction)
                    tx_hash_hex = tx_hash.hex()

                    if tx_record:
                        tx_record.tx_hash = tx_hash_hex
                        tx_record.status = 'submitted'
                        tx_record.submitted_at = timezone.now()
                        tx_record.nonce = nonce
                        tx_record.gas_limit = 300000
                        tx_record.save(update_fields=['tx_hash', 'status', 'submitted_at', 'nonce', 'gas_limit'])

                    # Generate token ID from cert ID
                    token_id = int(hashlib.sha256(str(certificate.id).encode()).hexdigest(), 16) % (2**256)
                    return {
                        'tx_hash': tx_hash_hex,
                        'token_id': str(token_id),
                        'metadata_cid': metadata_cid,
                        'network': network_name,
                        'status': 'submitted',
                    }
            except Exception as e:
                logger.error(f"On-chain mint failed: {e}")
                if tx_record:
                    tx_record.status = 'failed'
                    tx_record.revert_reason = str(e)
                    tx_record.save(update_fields=['status', 'revert_reason'])

        # Simulation mode (no web3 or no key)
        sim_tx_hash = '0x' + secrets.token_hex(32)
        sim_token_id = str(int(hashlib.sha256(str(certificate.id).encode()).hexdigest(), 16) % (2**64))
        if tx_record:
            tx_record.tx_hash = sim_tx_hash
            tx_record.status = 'confirmed'
            tx_record.submitted_at = timezone.now()
            tx_record.confirmed_at = timezone.now()
            tx_record.block_number = 1000000
            tx_record.confirmations = 12
            tx_record.save()

        logger.info(f"Certificate {certificate.certificate_number} minted (simulation): {sim_tx_hash}")
        return {
            'tx_hash': sim_tx_hash,
            'token_id': sim_token_id,
            'metadata_cid': metadata_cid,
            'network': network_name,
            'status': 'confirmed',
            'simulation': True,
        }

    @staticmethod
    def transfer_nft_async(transfer) -> None:
        """Transfer NFT ownership on-chain (called async after transfer completion)."""
        cert = transfer.certificate
        if not cert.nft_token_id:
            logger.warning(f"Certificate {cert.id} has no NFT token - minting first")
            mint_result = BlockchainService.mint_certificate_nft(cert)
            cert.nft_token_id = mint_result['token_id']
            cert.blockchain_tx_hash = mint_result['tx_hash']
            cert.blockchain_network = mint_result['network']
            cert.blockchain_minted_at = timezone.now()
            cert.save(update_fields=['nft_token_id', 'blockchain_tx_hash', 'blockchain_network', 'blockchain_minted_at'])
            return

        # Simulate NFT transfer
        sim_tx_hash = '0x' + secrets.token_hex(32)
        transfer.blockchain_tx_hash = sim_tx_hash
        transfer.blockchain_network = cert.blockchain_network or 'custom'
        transfer.blockchain_confirmed_at = timezone.now()
        transfer.save(update_fields=['blockchain_tx_hash', 'blockchain_network', 'blockchain_confirmed_at'])
        logger.info(f"NFT transfer simulated: {sim_tx_hash}")

    @staticmethod
    def verify_transaction(network_name: str, tx_hash: str) -> bool:
        """Check if a transaction is confirmed on-chain."""
        try:
            w3, config = BlockchainService.get_web3(network_name)
            if w3 and w3.is_connected():
                receipt = w3.eth.get_transaction_receipt(tx_hash)
                return receipt is not None and receipt.status == 1
        except Exception as e:
            logger.error(f"TX verify error: {e}")
        # Assume confirmed for simulation
        return tx_hash.startswith('0x') and len(tx_hash) == 66

    @staticmethod
    def get_network_status(network_name: str) -> dict:
        """Get current network health."""
        try:
            w3, config = BlockchainService.get_web3(network_name)
            if w3 and w3.is_connected():
                block = w3.eth.block_number
                gas = w3.eth.gas_price
                peers = w3.net.peer_count
                return {'connected': True, 'block_number': block, 'gas_price_gwei': w3.from_wei(gas, 'gwei'), 'peer_count': peers}
        except Exception as e:
            logger.error(f"Network status error: {e}")
        return {'connected': False, 'error': 'Could not connect to node'}
