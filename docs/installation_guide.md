# MLX-Server-Proxy Installation Instructions

## Introduction

- This process will install the application into the mlx-server-proxy folder of your home directory.

## Prerequisites

- For Apple silicon only.
- Python 3.13 or later is required.
- Git must be installed.

## Download the application from GitHub

- Open a terminal window and navigate to your home directory.

    ```bash
    cd ~
    ```

- Run the following command to clone the application into your home directory.

    ```bash
    git clone https://github.com/mabennett1973/mlx-server-proxy.git
    ```

## Create a virtual environment and install dependencies

- Installing dependencies into a virtual environment is strongly recommended to minimise the risk of package and module version conflicts.

- Navigate to the application directory and create a virtual environment:

    ```bash
    cd ~/mlx-server-proxy
    python3 -m venv .venv
    ```

- Activate the virtual environment.

    ```bash
    source .venv/bin/activate
    ```

- Upgrade pip and install the required dependencies.

    ```bash
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    ```

## Create desktop shortcuts

- If you would like desktop shortcuts for easier starting and stopping of the servers, use the following:

    ```bash
    # Make the command files executable
    chmod +x ~/mlx-server-proxy/*.command

    # Copy the command files to the Desktop
    cp ~/mlx-server-proxy/*.command ~/Desktop
    ```

## Next Steps

- Before running the application, you must download and setup your models.
- Refer to [install_models.md](install_models.md).