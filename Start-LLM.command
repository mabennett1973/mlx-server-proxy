#!/bin/zsh
#  Copy to desktop

cd ~/mlx-llm-server-proxy || exit 1

source .venv/bin/activate || exit 1

python start_llm.py

echo
echo "You can close this Terminal window."