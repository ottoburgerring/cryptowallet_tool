# wallet_cli.py

import click
import os
import time
import json
import uuid # For file naming
from crypto_utils import (
    generate_keypair, load_keys_from_config, load_ledger, save_ledger, 
    calculate_balance, sign_transaction, get_all_transactions, verify_transaction, 
    get_tx_hash, load_pending_tx, save_pending_tx, calculate_block_hash
)

# --- Global Settings ---
CONFIG_FILE = 'config.json'
COIN_NAME = "EduCoin"
GENESIS_MINT_AMOUNT = 100
MINER_REWARD = 10 # Reward for creating a block

# --- Context Helper (No Change) ---
def get_keys_and_context(ctx):
    """Loads keys and handles errors, storing results in context."""
    # ... (Keep existing implementation) ...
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

# --- Key Management ---

@cli.command()
# ... (Keep generate_config command) ...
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
    

[Image of cryptographic key pair (private and public key) graphic]


@cli.command(name='export-key')
@click.option('--private', is_flag=True, help='Export the private key (USE WITH CAUTION).')
@click.pass_context
def export_key(ctx, private):
    """Exports the public or private key to a file."""
    get_keys_and_context(ctx)
    address = ctx.obj['ADDRESS']
    
    if private:
        click.echo(click.style("⚠️ WARNING: You are about to export your PRIVATE KEY. Anyone with this file can spend your coins!", fg='red'))
        if not click.confirm("Do you really want to export the private key?", default=False):
            click.echo("Private key export aborted.")
            return

        key_data = ctx.obj['PRIVATE_KEY'].private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ).decode('utf-8')
        filename = f"{address}_private.pem"
        key_type = "Private"
    else:
        key_data = ctx.obj['PUBLIC_KEY_PEM']
        filename = f"{address}_public.pem"
        key_type = "Public"

    with open(filename, 'w') as f:
        f.write(key_data)

    click.echo(click.style(f"\n✅ {key_type} key successfully exported to **{filename}**.", fg='green'))
    

# --- Transaction Management ---

@cli.command()
@click.pass_context
def balance(ctx):
    """Shows the balance of the current wallet address, minting initial coin if needed."""
    get_keys_and_context(ctx)
    address = ctx.obj['ADDRESS']
    ledger = load_ledger()
    
    # Initial Coin Minting (Simulated) - Put into the first block
    if not ledger:
        click.echo(click.style(f"Blockchain empty. Creating Genesis Block with initial {GENESIS_MINT_AMOUNT} {COIN_NAME}...", fg='yellow'))
        genesis_tx = {
            'sender': 'GENESIS',
            'recipient': address,
            'amount': GENESIS_MINT_AMOUNT,
            'timestamp': time.time(),
            'signature': 'UNSIGHED_GENESIS',
            'sender_pub_key': 'GENESIS_KEY'
        }
        genesis_block = {
            'index': 0,
            'timestamp': time.time(),
            'transactions': [genesis_tx],
            'previous_hash': '0',
            'nonce': 0 # Simple non-PoW nonce
        }
        genesis_block['hash'] = calculate_block_hash(genesis_block)
        ledger.append(genesis_block)
        save_ledger(ledger)
        
    final_balance = calculate_balance(address, ledger)
    
    click.echo(f"Wallet Address: **{address}**")
    click.echo(click.style(f"Current **{COIN_NAME}** Balance: **{final_balance:.2f}**", fg='cyan'))

@cli.command()
@click.option('--recipient', prompt='Recipient address', help='The address to send the coin to.')
@click.option('--amount', prompt='Amount to send', type=float, help='The amount of coin to transfer.')
@click.pass_context
def transfer(ctx, recipient, amount):
    """Creates a transaction and adds it to the pending pool."""
    get_keys_and_context(ctx)
    
    if amount <= 0:
        click.echo(click.style("Error: Amount must be greater than zero.", fg='red'))
        return
    
    sender_address = ctx.obj['ADDRESS']
    private_key = ctx.obj['PRIVATE_KEY']
    public_key_pem = ctx.obj['PUBLIC_KEY_PEM']

    ledger = load_ledger()
    pending_tx = load_pending_tx()
    # Check balance against confirmed and pending transactions
    all_txs = get_all_transactions(ledger) + pending_tx
    current_balance = calculate_balance(sender_address, [{'transactions': all_txs}])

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
    
    # 4. Add to the pending pool
    pending_tx.append(transaction_data)
    save_pending_tx(pending_tx)
    
    click.echo(click.style("\n✅ Transfer created successfully!", fg='green'))
    click.echo(f"Transaction sent to the **pending pool**. Run `mine` to confirm it.")
    

# --- NEW BLOCK MINING FUNCTION ---

@cli.command(name='mine')
@click.pass_context
def mine_block(ctx):
    """Simulates mining: packages pending transactions into a new block."""
    get_keys_and_context(ctx)
    miner_address = ctx.obj['ADDRESS']
    ledger = load_ledger()
    pending_tx = load_pending_tx()

    if not pending_tx:
        click.echo(click.style("No pending transactions to mine.", fg='yellow'))
        return

    last_block = ledger[-1] if ledger else None
    
    # 1. Create the **Coinbase (Reward) Transaction**
    # This transaction pays the miner the block reward.
    reward_tx = {
        'sender': 'MINING_REWARD',
        'recipient': miner_address,
        'amount': MINER_REWARD,
        'timestamp': time.time(),
        'signature': 'COINBASE_UNSIGNED',
        'sender_pub_key': 'COINBASE_KEY'
    }

    # 2. Create the new block
    new_block = {
        'index': (last_block['index'] + 1) if last_block else 1,
        'timestamp': time.time(),
        'transactions': [reward_tx] + pending_tx, # Reward TX is always first
        'previous_hash': last_block['hash'] if last_block else '0',
        'nonce': str(uuid.uuid4())[:8] # Simple placeholder for Proof-of-Work
    }

    # 3. Calculate and set the block hash
    new_block['hash'] = calculate_block_hash(new_block)

    # 4. Add block to the chain and clear pending transactions
    ledger.append(new_block)
    save_ledger(ledger)
    save_pending_tx([]) # Clear the pool
    
    click.echo(click.style("\n⛏️ Block Mined Successfully! ⛏️", fg='blue'))
    click.echo(f"Block Index: **{new_block['index']}**")
    click.echo(f"Block Hash: **{new_block['hash'][:16]}...**")
    click.echo(f"Transactions Confirmed: **{len(pending_tx)}**")
    click.echo(f"Mining Reward: **{MINER_REWARD:.2f} {COIN_NAME}** added to your balance.")
    

# --- History and Verification (Updated to handle blocks) ---

@cli.command(name='history')
@click.pass_context
def show_tx_history(ctx):
    """Shows the transaction history for the current wallet address."""
    get_keys_and_context(ctx)
    address = ctx.obj['ADDRESS']
    ledger = load_ledger()
    all_txs = get_all_transactions(ledger)
    
    user_txs = [tx for tx in all_txs if tx['sender'] == address or tx['recipient'] == address]
    
    if not user_txs:
        click.echo("No transaction history found for this address.")
        return

    click.echo(click.style(f"\nTransaction History for {address}:", fg='blue'))
    click.echo("---")
    
    for tx in user_txs:
        tx_hash = get_tx_hash(tx)
        ts = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(tx['timestamp']))
        status = click.style("VALID", fg='green') if verify_transaction(tx) else click.style("INVALID", fg='red')
        
        # Find which block the transaction belongs to for context
        block_index = next((block['index'] for block in ledger if tx in block['transactions']), '?')
        
        if tx['sender'] == address:
            click.echo(f"[{ts}] **{tx_hash}** (OUT, B#{block_index}) -> {tx['recipient'][:10]}... | Amount: -{tx['amount']:.2f} {COIN_NAME} | Status: {status}")
        else:
            tx_type = "MINED" if tx['sender'] == 'MINING_REWARD' else "IN"
            click.echo(f"[{ts}] **{tx_hash}** ({tx_type}, B#{block_index}) <- {tx['sender'][:10]}... | Amount: +{tx['amount']:.2f} {COIN_NAME} | Status: {status}")
    click.echo("---")


@cli.command(name='verify')
@click.argument('tx_id')
def verify_tx_hash(tx_id):
    """Verifies a single transaction by its hash (ID)."""
    ledger = load_ledger()
    all_txs = get_all_transactions(ledger)
    
    # Find the transaction by its simplified hash ID
    target_tx = next((tx for tx in all_txs if get_tx_hash(tx) == tx_id), None)
            
    if not target_tx:
        click.echo(click.style(f"Error: Transaction with ID '{tx_id}' not found in the ledger.", fg='red'))
        return

    # Find the block for display
    block_index = next((block['index'] for block in ledger if target_tx in block['transactions']), '?')

    # Display basic details
    click.echo(f"\n--- Transaction Details (ID: **{tx_id}**) ---")
    click.echo(f"Block Index: **{block_index}**")
    click.echo(f"Sender: {target_tx['sender']}")
    click.echo(f"Recipient: {target_tx['recipient']}")
    click.echo(f"Amount: {target_tx['amount']:.2f} {COIN_NAME}")
    click.echo(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(target_tx['timestamp']))}")

    # Perform Verification
    is_valid = verify_transaction(target_tx)
    
    if is_valid:
        click.echo(click.style("\n✅ Transaction Signature Status: **VALID**", fg='green'))
    else:
        click.echo(click.style("\n❌ Transaction Signature Status: **INVALID**", fg='red'))

if __name__ == '__main__':
    cli(obj={})
