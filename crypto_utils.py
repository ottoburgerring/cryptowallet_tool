# crypto_utils.py

import json
import os
import base64
import time
import hashlib # For block hashing
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.backends import default_backend

# --- Global Constants ---
CONFIG_FILE = 'config.json'
LEDGER_FILE = 'ledger.json'
# Transactions waiting to be included in a block
PENDING_TX_FILE = 'pending_tx.json'

# --- Key and Address Management (No Change) ---
# ... (Keep generate_keypair, load_keys_from_config, sign_transaction, 
# verify_transaction, get_tx_hash from the previous version) ...

def generate_keypair():
    """Generates a new RSA private/public key pair."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )
    public_key = private_key.public_key()
    
    # Serialize keys to PEM format
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    
    # A simple 'address' derived from the public key
    hasher = hashes.Hash(hashes.SHA256(), backend=default_backend())
    hasher.update(public_pem)
    address_hash = hasher.finalize()
    address = base64.b64encode(address_hash).decode('utf-8')[:32]
    
    return private_pem.decode('utf-8'), public_pem.decode('utf-8'), address

def load_keys_from_config():
    """Loads and deserializes keys from the config file."""
    if not os.path.exists(CONFIG_FILE):
        raise FileNotFoundError(f"Configuration file '{CONFIG_FILE}' not found.")
        
    with open(CONFIG_FILE, 'r') as f:
        config = json.load(f)
    
    # Deserialize keys
    private_key = serialization.load_pem_private_key(
        config['private_key'].encode('utf-8'),
        password=None,
        backend=default_backend()
    )
    public_key = serialization.load_pem_public_key(
        config['public_key'].encode('utf-8'),
        backend=default_backend()
    )
    
    # Public key PEM for including in transactions
    public_key_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode('utf-8')
    
    return {
        'ADDRESS': config['address'],
        'PRIVATE_KEY': private_key,
        'PUBLIC_KEY': public_key,
        'PUBLIC_KEY_PEM': public_key_pem
    }

def sign_transaction(private_key, transaction_data):
    """Signs a transaction hash with the private key."""
    # Use a copy of the data without signature or timestamp for canonical signing
    data_to_sign = {k: v for k, v in transaction_data.items() if k not in ['signature', 'timestamp']}
    data_bytes = json.dumps(data_to_sign, sort_keys=True).encode('utf-8')
    
    signer = private_key.signer(
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.MAX_LENGTH
        ),
        hashes.SHA256()
    )
    signer.update(data_bytes)
    signature = signer.finalize()
    return base64.b64encode(signature).decode('utf-8')

def verify_transaction(tx):
    """Verifies a single transaction's signature using the sender's public key."""
    if tx['sender'] == 'GENESIS':
        return True

    try:
        public_key = serialization.load_pem_public_key(
            tx['sender_pub_key'].encode('utf-8'),
            backend=default_backend()
        )
        
        verifier = public_key.verifier(
            base64.b64decode(tx['signature']),
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        
        # Data used for signing (must exclude signature, timestamp, etc.)
        data_to_verify = {k: v for k, v in tx.items() if k not in ['signature', 'timestamp']}
        data_bytes = json.dumps(data_to_verify, sort_keys=True).encode('utf-8')
        
        verifier.update(data_bytes)
        verifier.verify()
        return True
    except Exception:
        return False

def get_tx_hash(tx):
    """Generates a simple unique ID (hash) for a transaction."""
    tx_copy = tx.copy()
    tx_copy.pop('signature', None) 
    tx_copy.pop('timestamp', None) 
    
    data_bytes = json.dumps(tx_copy, sort_keys=True).encode('utf-8')
    hasher = hashes.Hash(hashes.SHA256(), backend=default_backend())
    hasher.update(data_bytes)
    return base64.b64encode(hasher.finalize()).decode('utf-8')[:16]

# --- Block Hashing ---

def calculate_block_hash(block):
    """Creates a SHA256 hash for a block."""
    # Create a canonical representation of the block (excluding its hash)
    block_copy = block.copy()
    block_copy.pop('hash', None) 
    
    block_string = json.dumps(block_copy, sort_keys=True).encode('utf-8')
    return hashlib.sha256(block_string).hexdigest()

# --- Ledger and Pending TX Management (Modified) ---

def load_ledger():
    """Loads the blockchain (list of blocks)."""
    if not os.path.exists(LEDGER_FILE):
        return []
    with open(LEDGER_FILE, 'r') as f:
        return json.load(f)

def save_ledger(ledger):
    """Saves the blockchain."""
    with open(LEDGER_FILE, 'w') as f:
        json.dump(ledger, f, indent=4)

def load_pending_tx():
    """Loads transactions waiting to be mined."""
    if not os.path.exists(PENDING_TX_FILE):
        return []
    with open(PENDING_TX_FILE, 'r') as f:
        return json.load(f)

def save_pending_tx(pending_tx):
    """Saves transactions waiting to be mined."""
    with open(PENDING_TX_FILE, 'w') as f:
        json.dump(pending_tx, f, indent=4)

def get_all_transactions(ledger):
    """Flattens the block list into a single transaction list."""
    all_txs = []
    for block in ledger:
        all_txs.extend(block.get('transactions', []))
    return all_txs

def calculate_balance(address, ledger):
    """Calculates the balance based on all verified transactions in all blocks."""
    balance = 0
    all_txs = get_all_transactions(ledger)
    for tx in all_txs:
        if not verify_transaction(tx):
            continue 
            
        if tx['sender'] == address:
            balance -= tx['amount']
        if tx['recipient'] == address:
            balance += tx['amount']
    return balance
