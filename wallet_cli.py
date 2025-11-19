# wallet_cli.py

import click
import os
import time
from crypto_utils import (
    generate_keypair, load_keys_from_config, load_ledger, save_ledger, 
    calculate_balance, sign_transaction, verify_transaction, get_tx_hash
)

# --- Global Settings ---
CONFIG_FILE = 'config.json'
COIN_NAME = "EduCoin"
GENESIS_MINT_AMOUNT = 100

# --- Context Helper ---

def get_keys_and_context(ctx):
    """Loads keys and handles errors, storing results in context."""
    try:
        keys = load_keys_from_config()
        ctx.obj.update(keys)
    except FileNotFoundError:
        click.echo(click.style(f"Error: Configuration file '{CONFIG_FILE}' not found. Run 'generate-config' first.", fg='red'))
        raise click.Abort()
    except Exception as e:
        click.echo(click.style(f"Error loading keys: {e}", fg='red'))
        raise click.Abort()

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

    private_key, public_key_pem, address = generate_keypair()

    config = {
        'private_key': private_key,
        'public_key': public_key_pem,
        'address': address
    }

    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=4)

    click.echo(click.style(f"\n🔑 Successfully generated new key pair and saved to '{CONFIG_FILE}'!", fg='green'))
    click.echo(f"Your new **{COIN_NAME}** Address: **{address}**")
    

@cli.command()
@click.pass_context
def balance(ctx):
    """Shows the balance of the current wallet address, minting initial coin if needed."""
    get_keys_and_context(ctx)
    address = ctx.obj['ADDRESS']
    ledger = load_ledger()
    
    # Initial Coin Minting (Simulated)
    if address not in [tx['recipient'] for tx in ledger]:
        click.echo(click.style(f"No initial balance found. Minting {GENESIS_MINT_AMOUNT} {COIN_NAME}...", fg='yellow'))
        initial_tx = {
            'sender': 'GENESIS',
            'recipient': address,
            'amount': GENESIS_MINT_AMOUNT,
            'timestamp': time.time(),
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
    get_keys_and_context(ctx)
    
    if amount <= 0:
        click.echo(click.style("Error: Amount must be greater than zero.", fg='red'))
        return
    
    sender_address = ctx.obj['ADDRESS']
    private_key = ctx.obj['PRIVATE_KEY']
    public_key_pem = ctx.obj['PUBLIC_KEY_PEM']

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
        'sender_pub_key': public_key_pem 
    }
    
    # 2. Sign the transaction
    signature = sign_transaction(private_key, transaction_data)
    
    # 3. Finalize the transaction
    transaction_data['signature'] = signature
    transaction_data['timestamp'] = time.time()
    
    # 4. Validate and Add to the ledger
    if not verify_transaction(transaction_data):
        click.echo(click.style("Transfer failed: Signature verification failed internally.", fg='red'))
        return

    ledger.append(transaction_data)
    save_ledger(ledger)
    
    click.echo(click.style("\n✅ Transfer successful!", fg='green'))
    click.echo(f"Sent **{amount:.2f} {COIN_NAME}** to **{recipient}**")
    

# --- NEW FUNCTIONS ---

@cli.command(name='history')
@click.pass_context
def show_tx_history(ctx):
    """Shows the transaction history for the current wallet address."""
    get_keys_and_context(ctx)
    address = ctx.obj['ADDRESS']
    ledger = load_ledger()
    
    user_txs = [tx for tx in ledger if tx['sender'] == address or tx['recipient'] == address]
    
    if not user_txs:
        click.echo("No transaction history found for this address.")
        return

    click.echo(click.style(f"\nTransaction History for {address}:", fg='blue'))
    click.echo("---")
    
    for tx in user_txs:
        tx_hash = get_tx_hash(tx)
        ts = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(tx['timestamp']))
        status = click.style("VALID", fg='green') if verify_transaction(tx) else click.style("INVALID", fg='red')
        
        if tx['sender'] == address:
            # Outgoing transaction
            click.echo(f"[{ts}] **{tx_hash}** (OUT) -> {tx['recipient'][:10]}... | Amount: -{tx['amount']:.2f} {COIN_NAME} | Status: {status}")
        else:
            # Incoming transaction
            click.echo(f"[{ts}] **{tx_hash}** (IN)  <- {tx['sender'][:10]}... | Amount: +{tx['amount']:.2f} {COIN_NAME} | Status: {status}")
    click.echo("---")


@cli.command(name='verify')
@click.argument('tx_id')
def verify_tx_hash(tx_id):
    """Verifies a single transaction by its hash (ID)."""
    ledger = load_ledger()
    
    # Find the transaction by its simplified hash ID
    target_tx = None
    for tx in ledger:
        if get_tx_hash(tx) == tx_id:
            target_tx = tx
            break
            
    if not target_tx:
        click.echo(click.style(f"Error: Transaction with ID '{tx_id}' not found in the ledger.", fg='red'))
        return

    # Display basic details
    click.echo(f"\n--- Transaction Details (ID: **{tx_id}**) ---")
    click.echo(f"Sender: {target_tx['sender']}")
    click.echo(f"Recipient: {target_tx['recipient']}")
    click.echo(f"Amount: {target_tx['amount']:.2f} {COIN_NAME}")
    click.echo(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(target_tx['timestamp']))}")

    # Perform Verification
    is_valid = verify_transaction(target_tx)
    
    if is_valid:
        click.echo(click.style("\n✅ Transaction Signature Status: **VALID** (Signed correctly by sender's private key)", fg='green'))
    else:
        click.echo(click.style("\n❌ Transaction Signature Status: **INVALID** (Signature does not match transaction data/public key)", fg='red'))

if __name__ == '__main__':
    cli(obj={})
