# MLX-LM-SERVER-PROXY Model Installation

## Introduction

- The application is designed to have local models installed in folder llm-models of the home folder.

## Prerequisites

- Installation of the application has been completed.
- The virtual enviroment is active.

## Create directory

- Create the directory for the models

    ```bash
    md ~/llm-models
    ```

## Download required models from Hugging Face (https://huggingface.co/)

- For each required model, substitute the correct names (`mlx-community/Qwen3.5-122B-A10B-mxfp4` is an example):

    ```bash
    hf download mlx-community/Qwen3.5-122B-A10B-mxfp4 \
        --local-dir ~/llm-models/Qwen3.5-122B-A10B-mxfp4
    ```

- This step will longer for larger models.
- Allow the download to complete.
- The model will now be located in the llm-models directory of the home folder.

## Configure the model settings

- For the model to be used, it must be configured.
- In a code editor, open '~/mlx-lm-server-proxy/config/models_config.py'
- Make an entry for the model you have downloaded, for example.

```python
MODELS = {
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
}
```

- Do not change `mlx_lm_defaults` or `MLX_ARGUMENTS` in the file unless you are fully aware of the implications.
- Save the file.

## Next steps

- The setup process is now completed.
- Use the desktop icons to start and stop the servers.