mlx_lm_defaults = {
    # Model settings
    "temp": 0.0,
    "top_p": 1.0,
    "top_k": 0,
    "min_p": 0,
    "max_tokens": 512
}

MLX_ARGUMENTS = [
    'model', 'adapter_path', 'host', 'port', 'allowed_origins', 'draft_model',
    'num_draft_tokens', 'trust_remote_code', 'log_level', 'chat_template',
    'use_default_chat_template', 'temp', 'top_p', 'top_k', 'min_p', 'max_tokens',
    'chat_template_args', 'decode_concurrency', 'prompt_concurrency', 'prefill_step_size',
    'prompt_cache_size', 'prompt_cache', 'kv_bits', 'kv_group_size', 'quantized_kv_start', 'pipeline'
]

MODELS = {
    # Heavy general
    "mlx-community/Qwen3.5-122B-A10B-mxfp4": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3.5-122B-A10B-mxfp4',
        "active": True,
        "temp": 0.5,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": 32000,
        "chat_template_args": {
            "thinking": True
        }
    },
    "mlx-community/gpt-oss-120b-mxfp4-bf16": {
        **mlx_lm_defaults,
        "rel_path": 'gpt-oss-120b-mxfp4-bf16',
        "active": True,
        "temp": 0.5,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": 32000,
        "chat_template_args": {
            "reasoning_effort": "medium"
        }
    },
    # Coding
    "mlx-community/Qwen3-Coder-Next-6Bit": {
            **mlx_lm_defaults,
            "rel_path": 'Qwen3-Coder-Next-6Bit',
            "active": True,
            "temp": 0.2,
            "top_p": 0.95,
            "top_k": 20,
            "max_tokens": 32000,
            "chat_template_args": {
                "thinking": True
            }
        },
    "mlx-community/Qwen3-Coder-30B-A3B-Instruct-8bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3-Coder-30B-A3B-Instruct-8bit',
        "active": False,
        "temp": 0.3,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": 16000,
        "chat_template_args": {
            "thinking": True
        }
    },
    "mlx-community/Qwopus3.6-35B-A3B-Coder-8bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwopus3.6-35B-A3B-Coder-8bit',
        "active": False,
        "temp": 0.2,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": 16000,
        "context": 64000,
        'chat_template_args': {"thinking": True}
    },
    # Medium general
    "mlx-community/Qwen3.8-27B-8bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3.8-27B-8bit',
        "active": True,
        "temp": 0.3,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": 16000,
        "chat_template_args": {
            "thinking": True,
            "reasoning_effort": "medium",
            "preserve_thinking": False
        }
    },
    "mlx-community/Qwen3.5-35B-A3B-8bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3.5-35B-A3B-8bit',
        "active": False,
        "temp": 0.8,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": 12000,
        "chat_template_args": {
            "thinking": False
        }
    },
    # Light general
    "mlx-community/Qwen3.5-9B-8bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3.5-9B-8bit',
        "active": False,
        "temp": 0.7,
        "top_p": 0.9,
        "top_k": 20,
        "max_tokens": 8000,
        "chat_template_args": {
            "thinking": False
        }
    },
    "mlx-community/Qwen3-4B-Instruct-2507-4bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3-4B-Instruct-2507-4bit',
        "active": False,
        "temp": 0.7,
        "top_p": 0.9,
        "top_k": 20,
        "max_tokens": 8000,
        "chat_template_args": {
            "thinking": False
        }
    },
    # Fly
    "mlx-community/Qwen3.5-0.8B-5bit": {
        **mlx_lm_defaults,
        "rel_path": 'Qwen3.5-0.8B-5bit',
        "active": False,
        "temp": 0.6,
        "top_p": 0.8,
        "top_k": 20,
        "max_tokens": 2000,
        "chat_template_args": {
            "thinking": False
        }
    },
}