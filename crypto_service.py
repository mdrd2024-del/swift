# services/crypto_service.py
import logging
from flask import current_app
from utils.validators import validate_crypto_address
import requests

logger = logging.getLogger(__name__)

class CryptoService:
    def __init__(self):
        self.config = current_app.config
        self.private_key = self.config.get('CRYPTO_PRIVATE_KEY')
        self.public_key = self.config.get('CRYPTO_PUBLIC_KEY')
        self.infura_id = self.config.get('INFURA_PROJECT_ID')
        self.bitcoin_network = self.config.get('BITCOIN_NETWORK', 'bitcoin')
        self.solana_rpc = self.config.get('SOLANA_RPC_URL', 'https://api.mainnet-beta.solana.com')

        if not self.private_key:
            logger.warning("⚠️ CRYPTO_PRIVATE_KEY غير موجود في الإعدادات")
        if not self.public_key:
            logger.warning("⚠️ CRYPTO_PUBLIC_KEY غير موجود في الإعدادات")

    def send_crypto_payout(self, network, to_address, amount, token='USDT'):
        net = network.lower()
        if not validate_crypto_address(to_address, net):
            return {'success': False, 'error': f'عنوان {net} غير صالح'}

        try:
            if net == 'trc20':
                return self._send_trc20(to_address, amount)
            elif net == 'erc20':
                return self._send_erc20(to_address, amount)
            elif net == 'bep20':
                return self._send_bep20(to_address, amount)
            elif net == 'bitcoin':
                return self._send_bitcoin(to_address, amount)
            elif net == 'solana':
                return self._send_solana(to_address, amount)
            else:
                return {'success': False, 'error': f'شبكة {net} غير مدعومة'}
        except ImportError as e:
            logger.error(f"مكتبة مفقودة: {e}")
            return {'success': False, 'error': f'مكتبة غير مثبتة: {str(e)}'}
        except Exception as e:
            logger.exception(f"Crypto send error: {e}")
            return {'success': False, 'error': str(e)}

    def _send_trc20(self, to_address, amount_usdt):
        """إرسال TRC20 باستخدام tronpy"""
        try:
            from tronpy import Tron
            from tronpy.keys import PrivateKey
            
            if not self.private_key:
                return {'success': False, 'error': 'المفتاح الخاص غير موجود'}

            client = Tron()
            priv_key = PrivateKey(bytes.fromhex(self.private_key))
            contract = client.get_contract('TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t')
            amount_sun = int(float(amount_usdt) * 1_000_000)

            tx = (contract.functions.transfer(to_address, amount_sun)
                  .with_owner(priv_key.public_key.to_address())
                  .fee_limit(20_000_000)
                  .build()
                  .sign(priv_key)
                  .broadcast())

            txid = tx.get('txid') or tx.get('id')
            return {'success': True, 'txid': str(txid)}

        except ImportError:
            logger.warning("tronpy غير مثبت، جارٍ استخدام tronapi")
            return self._send_trc20_legacy(to_address, amount_usdt)

    def _send_trc20_legacy(self, to_address, amount_usdt):
        """إرسال TRC20 باستخدام tronapi (بديل)"""
        try:
            from tronapi import Tron
            tron = Tron()
            tron.private_key = self.private_key
            contract = tron.get_contract('TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t')
            amount_sun = int(float(amount_usdt) * 1_000_000)
            tx = contract.functions.transfer(to_address, amount_sun).send()
            return {'success': True, 'txid': tx.get('txid', str(tx))}
        except ImportError:
            return {'success': False, 'error': 'مكتبة tronpy أو tronapi غير مثبتة'}

    # ... باقي الدوال بنفس الصيغة ...


    def _send_bep20(self, to_address, amount_usdt):
        from web3 import Web3
        w3 = Web3(Web3.HTTPProvider("https://bsc-dataseed.binance.org/"))
        contract_addr = '0x55d398326f99059fF775485246999027B3197955'
        abi = [{"constant": False, "inputs": [{"name": "_to", "type": "address"}, {"name": "_value", "type": "uint256"}],
                "name": "transfer", "outputs": [{"name": "", "type": "bool"}], "type": "function"}]
        contract = w3.eth.contract(address=contract_addr, abi=abi)
        amount_wei = int(amount_usdt * 10**18)
        tx = contract.functions.transfer(to_address, amount_wei).build_transaction({
            'from': self.public_key,
            'gas': 100000,
            'gasPrice': w3.eth.gas_price,
            'nonce': w3.eth.get_transaction_count(self.public_key)
        })
        signed = w3.eth.account.sign_transaction(tx, self.private_key)
        tx_hash = w3.eth.send_raw_transaction(signed.rawTransaction)
        return {'success': True, 'txid': tx_hash.hex()}

    def _send_bitcoin(self, to_address, amount_btc):
        from bitcoinlib.services.bitcoind import BitcoindClient
        client = BitcoindClient(network=self.config['BITCOIN_NETWORK'])
        tx = client.send(to_address, amount_btc, self.public_key, self.private_key)
        return {'success': True, 'txid': tx.txid}

    def _send_solana(self, to_address, amount_sol):
        from solana.rpc.api import Client
        from solders.keypair import Keypair
        client = Client(self.config['SOLANA_RPC_URL'])
        keypair = Keypair.from_base58_string(self.private_key)
        response = client.transfer(to_address, int(amount_sol * 1e9), keypair)
        return {'success': True, 'txid': response.get('result', str(response))}
