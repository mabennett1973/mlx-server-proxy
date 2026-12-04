# Installation

## Create a virtual environment
```
#!/bin/zsh
python3 -m venv .venv
```

## Activate the virtual environment
```
#!/bin/zsh
source .venv/bin/activate
```

## Upgrade PIP
```
#!/bin/zsh
python -m pip install --upgrade pip
```

## Install dependencies
```
#!/bin/zsh
pip install -r requirements.txt
```

# Diagnostics

## Determine what is listening on a port
```
#!/bin/zsh
lsof -nP -iTCP:9121 -sTCP:LISTEN
```

## Get models test
```
#!/bin/zsh
curl -s http://localhost:9121/v1/models \
  -H "Accept: application/json" | python -m json.tool
```

## Test streaming from command line
```
#!/bin/zsh
curl -N http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{
    "model": "'mlx.server.local.active'",
    "messages": [
      {
        "role": "user",
        "content": "Count from 1 to 5, putting each number on a new line."
      }
    ],
    "chat_template_kwargs": {
      "enable_thinking": false
    },
    "stream": true
  }'
```

# Download models to specific directory
* Ensure the venv is activated to access huggingface_hub

```
#!/bin/zsh
hf download mlx-community/Qwen3.5-0.8B-5bit \
  --local-dir ~/llm-models/Qwen3.5-0.8B-5bit
```

# Issue resolution (Tool calls)

The pinned version of mlx-lm (86e9b35) titled “Text-based state machine for tool/reasoning parsing” committed on 8 Jul 26 is used to resolve an issue with a bug in how MLX-LM recognised reasoning and tool-call markers during generation, rather than a general model-loading or inference-speed fix. This may be resolved by version mlx-lm 0.32.2 (16 Oct 26) or later, but requires verification testing.