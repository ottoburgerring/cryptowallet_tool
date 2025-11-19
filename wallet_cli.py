import click
import json
import os
import base64
import time
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.backends import default_backend

# --- Global Settings ---
CONFIG_FILE = 'config.json'
LEDGER_FILE = 'ledger.json'
COIN_NAME = "EduCoin"

# --- Core Cryptography Functions ---

def generate_keypair():
    """Generates a new RSA private/public key pair."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )
    public_key = private_key.public_key()
    
    # Serialize keys to PEM format (Base64-encoded bytes)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    
    # A simple 'address' derived from the public key (NOT a proper crypto address)
    address = base64.b64encode(public_pem).decode('utf-8')[:32]
    
    return private_pem.decode('utf-8'), public_pem.decode('utf-8'), address

def get_keys(ctx):
    """Loads keys from the config file and sets them in the context."""
    if not os.path.exists(CONFIG_FILE):
        click.echo(click.style(f"Error: Configuration file '{CONFIG_FILE}' not found.", fg='red'))
        raise click.Abort()
        
    try:
        with open(CONFIG_FILE, 'r') as f:
            config = json.load(f)
        
        ctx.obj['ADDRESS'] = config['address']
        
        # Deserialize keys
        ctx.obj['PRIVATE_KEY'] = serialization.load_pem_private_key(
            config['private_key'].encode('utf-8'),
            password=None,
            backend=default_backend()
        )
        ctx.obj['PUBLIC_KEY'] = serialization.load_pem_public_key(
            config['public_key'].encode('utf-8'),
            backend=default_backend()
        )
        
    except Exception as e:
        click.echo(click.style(f"Error loading keys: {e}", fg='red'))
        raise click.Abort()

def sign_transaction(private_key, transaction_data):
    """Signs a transaction hash with the private key."""
    data_bytes = json.dumps(transaction_data, sort_keys=True).encode('utf-8')
    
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

def verify_transaction(public_key_pem, transaction_data, signature_b64):
    """Verifies a transaction signature using the public key."""
    try:
        public_key = serialization.load_pem_public_key(
            public_key_pem.encode('utf-8'),
            backend=default_backend()
        )
        
        verifier = public_key.verifier(
            base64.b64decode(signature_b64),
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        data_bytes = json.dumps(transaction_data, sort_keys=True).encode('utf-8')
        verifier.update(data_bytes)
        verifier.verify()
        return True
    except Exception:
        return False


# --- Ledger (Simulated Blockchain) Functions ---

def load_ledger():
    """Loads the transaction ledger (simulated blockchain)."""
    if not os.path.exists(LEDGER_FILE):
        return []
    with open(LEDGER_FILE, 'r') as f:
        return json.load(f)

def save_ledger(ledger):
    """Saves the transaction ledger."""
    with open(LEDGER_FILE, 'w') as f:
        json.dump(ledger, f, indent=4)

def calculate_balance(address, ledger):
    """Calculates the balance for a given address."""
    balance = 0
    for tx in ledger:
        # Verify the transaction first (critical step)
        tx_data = {k: v for k, v in tx.items() if k not in ['signature', 'timestamp']}
        if not verify_transaction(tx['sender_pub_key'], tx_data, tx['signature']):
            continue # Skip invalid transactions
            
        if tx['sender'] == address:
            balance -= tx['amount']
        if tx['recipient'] == address:
            balance += tx['amount']
    return balance


# --- Click CLI Commands ---

@click.group()
@click.pass_context
def cli(ctx):
    """A simplified CLI tool for managing cryptographic keys and EduCoin transactions."""
    ctx.ensure_object(dict)
    click.echo(f"✨ Welcome to the **{COIN_NAME}** Wallet CLI ✨")

@cli.command()
def generate_config():
    """Generates a new key pair and saves them to the configuration file."""
    if os.path.exists(CONFIG_FILE):
        if not click.confirm(f"'{CONFIG_FILE}' already exists. Overwrite?", default=False):
            click.echo(click.style("Key generation aborted.", fg='yellow'))
            return

    private_key, public_key, address = generate_keypair()

    config = {
        'private_key': private_key,
        'public_key': public_key,
        'address': address
    }

    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=4)

    click.echo(click.style(f"\n🔑 Successfully generated new key pair and saved to '{CONFIG_FILE}'!", fg='green'))
    click.echo(f"Your new **{COIN_NAME}** Address: **{address}**")
    click.echo("

[Image of a cryptographic key pair (private and public key) graphic]
")

# --- Coin/Balance Management (Requires Keys) ---

@cli.command()
@click.pass_context
def balance(ctx):
    """Shows the balance of the current wallet address."""
    get_keys(ctx)
    address = ctx.obj['ADDRESS']
    ledger = load_ledger()
    
    # We must first create some initial coin (a "genesis" transaction or a "mint")
    # This is a highly simplified concept for this example.
    if address not in [tx['recipient'] for tx in ledger]:
        click.echo(click.style("No initial balance found. Minting 100 EduCoin...", fg='yellow'))
        initial_tx = {
            'sender': 'GENESIS',
            'recipient': address,
            'amount': 100,
            'timestamp': time.time(),
            # For simplicity, Genesis transactions are unsigned in this example
            'signature': 'UNSIGHED_GENESIS',
            'sender_pub_key': 'GENESIS_KEY'
        }
        ledger.append(initial_tx)
        save_ledger(ledger)
        
    final_balance = calculate_balance(address, ledger)
    
    click.echo(f"Wallet Address: **{address}**")
    click.echo(click.style(f"Current **{COIN_NAME}** Balance: **{final_balance:.2f}**", fg='cyan'))

@cli.command()
@click.option('--recipient', prompt='Recipient address', help='The address to send the coin to.')
@click.option('--amount', prompt='Amount to send', type=float, help='The amount of coin to transfer.')
@click.pass_context
def transfer(ctx, recipient, amount):
    """Transfers coin from the current wallet to a recipient."""
    get_keys(ctx)
    
    if amount <= 0:
        click.echo(click.style("Error: Amount must be greater than zero.", fg='red'))
        return
    
    sender_address = ctx.obj['ADDRESS']
    private_key = ctx.obj['PRIVATE_KEY']
    public_key_pem = serialization.load_pem_public_key(
        ctx.obj['PUBLIC_KEY'].public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ),
        backend=default_backend()
    ).public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode('utf-8')

    ledger = load_ledger()
    current_balance = calculate_balance(sender_address, ledger)

    if current_balance < amount:
        click.echo(click.style(f"Error: Insufficient balance. Available: {current_balance:.2f}", fg='red'))
        return

    # 1. Create the base transaction data
    transaction_data = {
        'sender': sender_address,
        'recipient': recipient,
        'amount': amount,
        'timestamp': time.time(),
        'sender_pub_key': public_key_pem # The recipient needs this to verify the signature
    }
    
    # 2. Sign the transaction
    signature = sign_transaction(private_key, transaction_data)
    
    # 3. Finalize the transaction
    transaction_data['signature'] = signature
    
    # 4. Add to the ledger (Simulate broadcasting to the network)
    ledger.append(transaction_data)
    save_ledger(ledger)
    
    click.echo(click.style("\n✅ Transfer successful!", fg='green'))
    click.echo(f"Sent **{amount:.2f} {COIN_NAME}** to **{recipient}**")
    click.echo("")


if __name__ == '__main__':
    cli(obj={})
