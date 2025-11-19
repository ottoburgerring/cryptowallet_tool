Work in progress. Does not work. Just screwing around. 

# cryptowallet_toolsudo apt install python3-pip
python wallet_cli.py balance
python wallet_cli.py transfer

python wallet_cli.py generate-config
python wallet_cli.py history
# This will show the initial 'GENESIS' transaction.

python wallet_cli.py transfer
# Send some coin to a dummy address.

python wallet_cli.py verify <PASTED_TX_ID>
# e.g., python wallet_cli.py verify MjY3ZDVhNTAyMjI4
