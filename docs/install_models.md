# MLX-LM-SERVER-PROXY Model Installation

## Introduction

- The application is configured to store locally installed models in a directory called llm-models within your home directory.
- Each model is stored in its own subdirectory.

## Prerequisites

- Installation of the application has been completed.
- The Python virtual environment is active.
- An internet connection is available for downloading models.

## Create directory

- Open a terminal window and create the directory for storing models.

    ```bash
    mkdir -p ~/llm-models
    ```

## Download required models from Hugging Face

- Models are downloaded from Hugging Face.
- For each model you wish to install, substitute the appropriate Hugging Face repository name.
- The following is an example using mlx-community/Qwen3.5-122B-A10B-mxfp4.

    ```bash
    hf download mlx-community/Qwen3.5-122B-A10B-mxfp4 \
        --local-dir ~/llm-models/Qwen3.5-122B-A10B-mxfp4
    ```

- The download may take considerable time, particularly for larger models.
- Ensure you have sufficient available disk space before starting the download.
- Allow the download to complete before proceeding.
- Once completed, the model files will be located in the llm-models directory within your home directory.

## Configure the model settings

- Before a downloaded model can be used by the application, it must be added to the model configuration.
- Open the following file in your preferred code editor:

  `~/mlx-lm-server-proxy/config/models_config.py`

- Add an entry for each model you have downloaded.
- The following is an example configuration for the model downloaded in the previous step:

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
- The key for the entry must match the actual model name.
- The rel_path value must match the name of the model's directory inside ~/llm-models.
- The active setting determines whether the model is enabled for use.
- The other settings control various aspects of model generation.
- Do not change mlx_lm_defaults or MLX_ARGUMENTS in the file unless you fully understand the implications.
- Save the configuration file.

## Next steps

- The model installation and configuration process is now complete.
- Use the desktop shortcuts to start and stop the servers.