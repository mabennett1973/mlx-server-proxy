#!/bin/zsh
#  Copy to desktop

cd ~/mlx-lm-server-proxy || exit 1

source .venv/bin/activate || exit 1

python start.py

echo
echo "You can close this Terminal window."