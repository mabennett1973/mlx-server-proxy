# MLX-Server-Proxy Model Installation

## Introduction

- The application is configured to store locally installed models in a directory called llm-models/ within your home directory.
- Each model is stored in its own subdirectory.

## Prerequisites

- Installation of the application has been completed.
- The Python virtual environment is active.
- The Hugging Face CLI (`hf`) is installed (`pip install -U huggingface_hub`).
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

  `~/mlx-server-proxy/config/model_config.toml`

- Add an entry for each model you have downloaded.
- This must be valid toml or the startup will fail.
- The following is an example configuration for the model downloaded in the previous step:

```toml
# MODEL CONFIGURATION START
["mlx-community/Qwen3.5-122B-A10B-mxfp4"]

    # CONFIG SYSTEM FOR MODEL
    ["mlx-community/Qwen3.5-122B-A10B-mxfp4".system_config]

        # SERVER FOR MODEL (VLM OR LM)
        model_server = "LM"

        # PATH TO MODEL IN MODELS FOLDER
        rel_path = "Qwen3.5-122B-A10B-mxfp4"

        # IS MODEL TO BE USED
        active = true

        # KEYS THAT GIVE ACCESS TO THIS MODEL (OPTIONAL)
        access_keys = [

        ]

        # PARAMS TO INJECT INTO EVERY COMPLETION REQUEST
        ["mlx-community/Qwen3.5-122B-A10B-mxfp4".system_config.request_inject]

    # CONFIG MODEL PARAMS (MODEL SPECIFIC)
    ["mlx-community/Qwen3.5-122B-A10B-mxfp4".model_config]
        temp = 0.5
        top_p = 0.95
        top_k = 20
        max_tokens = 32000
        chat_template_args = {thinking = true}
```

- For each model to be added, create a toml block that uses the model tag (such as that on Hugging Face) as the key.
- If the model name includes symbols, then it must be enclosed in double quotations.
- The `system_config` block contains settings for establishing the server for that model.
    - `model_server`: Specifies whether to use the mlx-lm.server or mlx-vlm.server. Determine this from the Hugging Face model card for the model you are using.
    - `rel_path`: This directs the proxy server to the correct model in the downloaded models folder. It must match the folder name. You are recommended to use a name that relates to the model card.
    - `active`: Is this model active and displayed as an option for start up or not. Use this to select which models are available to startup.
    - `access_keys`: This enables a degree of control over access to the model. If the list is empty or not provided, then access control is disabled.
    - `request_inject`: If you require every chat request to contain specific fields that are not supported by mlx-lm or mlx-vlm as server settings, then key and value pairs in this field will be injected by the proxy as a default.
- The `model_config` block enables arguments to be provided to either the mlx-lm or mlx-vlm start up. For example, providing top_p = 0.5 will convert into a --top-p 0.5 argument being provided to the server start command.
    - Key values inserted in here are specific to the server and model being used. Check the model documentation.
    - Key values not supported by the server will cause a start up failure, recorded in the mlx log file.

## Next steps

- The model installation and configuration process is now complete.
- Use the desktop shortcuts to start and stop the servers.