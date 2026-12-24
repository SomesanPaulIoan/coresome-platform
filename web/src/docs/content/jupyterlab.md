# JupyterLab

Coresome's JupyterLab template provides a browser notebook environment backed by a dedicated GPU allocation. The Jupyter server stays inside the workload container on loopback; Coresome's authenticated workspace gateway connects your browser to the approved deployment origin.

## Objective

Open an isolated JupyterLab workspace, verify CUDA in a notebook, run a small computation, install a project dependency into `/workspace`, persist a notebook across restart and export the result.

## Prerequisites

- An approved account and a READY JupyterLab deployment.
- A qualified GPU configuration shown in the catalog.
- Enough encrypted SSD for notebooks, data and project output.

No personal SSH key is required. A personal SSH key can still be added for a separate terminal connection, but the notebook origin remains isolated from the dashboard and public SSH ingress.

## Recommended configuration

One qualified GPU is suitable for notebook development and small experiments. The image inherits PyTorch, CUDA, NumPy, Pandas, Transformers, Accelerate, Matplotlib, Plotly and other preinstalled scientific libraries. Use the exact host/GPU/count shown in the catalog; RTX 5080 multi-GPU notebook configurations require same-NUMA placement.

## Supported GPU requirements

Deploy JupyterLab from the live template selector. A notebook can import CUDA libraries, but it cannot change the scheduler's device allocation. Check `torch.cuda.device_count()` and use only the GPUs assigned to the instance. A kernel process that exceeds CPU, memory, PID or VRAM limits can be terminated by the runtime; it does not receive another tenant's resources.

## Step-by-step instructions

### 1. Open JupyterLab

After deployment reaches **READY**, select **Open JupyterLab** on the instance page. Use that action each time; do not construct a raw notebook URL or try to tunnel a Jupyter port through SSH. Opening a new browser tab does not create another GPU reservation.

### 2. Verify CUDA in a notebook

Create a notebook under `/workspace/notebooks/` and run:

~~~python
import platform
import torch

print("python:", platform.python_version())
print("torch:", torch.__version__)
print("cuda available:", torch.cuda.is_available())
print("device count:", torch.cuda.device_count())
for index in range(torch.cuda.device_count()):
    print(index, torch.cuda.get_device_name(index))

x = torch.randn((1024, 1024), device="cuda")
print((x @ x.T).shape)
~~~

Expected output shows CUDA available, the allocated device count and a matrix-multiplication shape. If `device_count` is zero, the kernel is not running with the intended allocated environment; open a fresh kernel and inspect the instance state rather than installing a different PyTorch.

### 3. Create a project environment

The system libraries are read-only. Keep additional packages under `/workspace`:

~~~bash
coresome-new-env /workspace/notebook-venv
source /workspace/notebook-venv/bin/activate
python -m pip check
~~~

The helper uses `--system-site-packages`, so the environment inherits CUDA and the qualified PyTorch stack without copying it. Install only what the project needs, and record versions in a `requirements.txt` file under `/workspace`. In JupyterLab, select a kernel that uses the project environment when appropriate.

### 4. Train or run inference

Use the notebook for a small job first. Save checkpoints and datasets to explicit paths under `/workspace`, not to the container root. For long cells, write progress and artifacts to disk so a disconnected browser tab does not erase the output. A notebook kernel is a process in the container; closing JupyterLab does not by itself stop the instance or end billing.

### 5. Persist and export

Notebooks, data and checkpoints under `/workspace` survive Stop/Start and Restart. Permanently terminating the instance destroys them. Use JupyterLab's download action for a portable `.ipynb`, or download the folder from File Manager. A notebook launched from the read-only examples directory can be copied first:

~~~bash
mkdir -p /workspace/notebooks
cp /opt/coresome/examples/cuda-check.ipynb /workspace/notebooks/
~~~

## Expected output

The verified CUDA notebook prints the allocated GPU model, a positive device count and the shape of a GPU computation. The notebook file appears under `/workspace/notebooks`, and exported data downloads through the isolated Jupyter origin.

## Troubleshooting

- **Jupyter unavailable:** wait for READY and use the instance action again. The gateway revokes access when the deployment is not ready.
- **Kernel cannot import a package:** activate the workspace environment or create one with `coresome-new-env`; do not run `sudo` or modify the base image.
- **CUDA error:** open a fresh kernel, run the verification cell and inspect [CUDA and GPU troubleshooting](/docs/cuda-troubleshooting).
- **Authentication or origin error:** sign in and open JupyterLab from the instance page. Do not hand-edit hostnames, ports or cookies.
- **Connection closes:** check the instance lifecycle and network status. Restart only when the instance is safe to restart and preserve the notebook first.

## Cleanup

Stop kernels you no longer need, download outputs and choose **Stop** to release the GPU while retaining files. Use **Terminate** only when the encrypted workspace can be deleted. Closing notebook tabs does not release the GPU or stop billing.

## Cost considerations

GPU billing starts at READY and continues until confirmed Stop or Terminate. A notebook that sits idle still consumes the reservation. Stop when you pause for a long period; Start reacquires compatible capacity on the same host. See [Credits and hourly pricing](/docs/credits-and-pricing) and [Storage and data persistence](/docs/storage-and-persistence).
