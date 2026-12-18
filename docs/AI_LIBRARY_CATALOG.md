# AI Runtime Installed Library Catalog

Date: 2026-12-18 UTC

This catalog records the packages actually installed in the signed
`phase2b2/pytorch-cuda` and `phase2b2/jupyterlab` images. The authoritative
resolution input is `containers/pytorch/requirements.txt`; the image also
installs the digest-pinned PyTorch `2.10.0+cu128` stack from the official
PyTorch index.

## Required direct imports

| Component | Version |
|---|---:|
| Python | 3.12.3 |
| pip / setuptools / wheel | 25.1.1 / 81.0.0 / 0.48.0 |
| PyTorch | 2.10.0+cu128 |
| TorchVision | 0.25.0+cu128 |
| TorchAudio | 2.10.0+cu128 |
| CUDA / NCCL | 12.8 / 2.27.5 |
| NumPy | 2.5.5 |
| SciPy | 1.18.1 |
| Pandas | 3.1.2 |
| scikit-learn | 1.10.0 |
| Matplotlib | 3.11.2 |
| Seaborn | 0.13.2 |
| Pillow | 13.0.0 |
| OpenCV headless | 5.1.0.95 |
| Transformers | 5.27.1 |
| Accelerate | 1.16.0 |
| Hugging Face Hub | 2.8.0 |
| Datasets | 5.2.0 |
| Tokenizers | 0.23.3 |
| Safetensors | 0.8.0 |
| SentencePiece | 0.2.3 |
| Sentence Transformers | 6.3.0 |
| PEFT | 0.22.0 |
| TRL | 1.20.0 |
| einops | 0.8.2 |
| tiktoken | 0.14.0 |
| TensorBoard | 2.22.0 |
| JupyterLab / Notebook | 4.7.0 / 7.7.0 |
| IPython / ipywidgets | 9.19.1 / 8.1.9 |
| Plotly | 7.2.0 |
| requests / httpx | 2.34.2 / 0.29.0 |

`python -m pip check` reports no broken requirements.

The runtime sets `USE_HUB_KERNELS=NO` for customer containers. This keeps
Transformers model loading on the PyTorch implementations shipped in the
reviewed image instead of downloading unqualified kernel packages from the
Internet at model-load time.

## Complete `python -m pip freeze`

```text
Jinja2==3.1.6
Markdown==3.11.4
MarkupSafe==3.0.4
PyYAML==6.0.5
Pygments==2.21.0
Send2Trash==2.2.0
Werkzeug==3.1.9
absl-py==2.5.1
accelerate==1.16.0
annotated-doc==0.0.7
annotated-types==0.8.0
anyio==4.16.0
argon2-cffi-bindings==26.2.0
argon2-cffi==25.1.0
arrow==1.4.0
asttokens==3.0.2
async-lru==2.5.0
attrs==26.1.0
babel==2.19.0
beautifulsoup4==4.15.0
certifi==2026.11.20
cffi==2.1.1
charset-normalizer==3.5.3
click==8.5.1
cloudpickle==3.1.3
comm==0.2.3
contourpy==1.4.0
cuda-bindings==12.9.4
cuda-pathfinder==1.6.0
cycler==0.12.1
datasets==5.2.0
debugpy==1.8.22
defusedxml==0.7.1
dill==0.4.1
einops==0.8.2
executing==2.3.0
fastjsonschema==2.22.3
filelock==4.6.2
fonttools==4.69.1
fqdn==1.6.0
fsspec==2026.9.0
grpcio==1.86.1
h11==0.16.0
hf-xet==1.8.2
httpcore2==2.18.1
httpcore==1.0.9
httpx2==2.18.1
httpx==0.29.0
huggingface_hub==2.8.0
idna==3.22
ipykernel==7.4.0
ipython==9.19.1
ipython_pygments_lexers==1.2.0
ipywidgets==8.1.9
isoduration==20.11.0
jedi==0.20.2
joblib==1.6.0
json5==0.17.3
jsonpointer==3.12
jsonschema-specifications==2025.9.1
jsonschema==4.26.0
jupyter-events==0.12.1
jupyter-lsp==2.3.1
jupyter_builder==1.4.0
jupyter_client==8.10.0
jupyter_core==5.9.1
jupyter_server==2.21.2
jupyter_server_terminals==0.5.4
jupyterlab==4.7.0
jupyterlab_pygments==0.3.0
jupyterlab_server==2.29.0
jupyterlab_widgets==3.0.17
kernels==0.19.3
kiwisolver==1.5.1
lark==1.3.1
markdown-it-py==4.4.0
matplotlib-inline==0.2.2
matplotlib==3.11.2
mdurl==0.1.2
mistune==3.4.0
mpmath==1.3.0
multiprocess==0.70.19
narwhals==2.31.0
nbclient==0.11.0
nbconvert==7.18.0
nbformat==5.11.1
nest-asyncio2==1.7.4
networkx==3.7
notebook==7.7.0
notebook_shim==0.2.4
numpy==2.5.5
nvidia-cublas-cu12==12.8.4.1
nvidia-cuda-cupti-cu12==12.8.90
nvidia-cuda-nvrtc-cu12==12.8.93
nvidia-cuda-runtime-cu12==12.8.90
nvidia-cudnn-cu12==9.10.2.21
nvidia-cufft-cu12==11.3.3.83
nvidia-cufile-cu12==1.13.1.3
nvidia-curand-cu12==10.3.9.90
nvidia-cusolver-cu12==11.7.3.90
nvidia-cusparse-cu12==12.5.8.93
nvidia-cusparselt-cu12==0.7.1
nvidia-nccl-cu12==2.27.5
nvidia-nvjitlink-cu12==12.8.93
nvidia-nvshmem-cu12==3.4.5
nvidia-nvtx-cu12==12.8.90
opencv-python-headless==5.1.0.95
packaging==26.4
pandas==3.1.2
pandocfilters==1.5.1
parso==0.8.8
peft==0.22.0
pexpect==4.9.0
pillow==13.0.0
platformdirs==4.16.0
plotly==7.2.0
prometheus_client==0.27.0
prompt_toolkit==3.0.53
protobuf==7.37.0
psutil==7.2.2
ptyprocess==0.7.0
pure_eval==0.2.4
pyarrow==26.0.1
pycparser==3.12
pydantic==2.14.4
pydantic_core==2.50.5
pyparsing==3.3.4
python-dateutil==4.0.0
python-json-logger==4.2.0
pyzmq==27.3.0
referencing==0.37.0
regex==2026.12.10
requests==2.34.2
rfc3339-validator==0.1.4
rfc3986-validator==0.1.1
rfc3987-syntax==1.1.0
rich==15.0.0
rpds-py==2026.9.1
safetensors==0.8.0
scikit-learn==1.10.0
scipy==1.18.1
seaborn==0.13.2
sentence-transformers==6.3.0
sentencepiece==0.2.3
setuptools==81.0.0
shellingham==1.5.4
six==1.17.0
soupsieve==4.1.5
stack-data==0.6.3
sympy==1.14.0
tensorboard-data-server==0.7.2
tensorboard==2.22.0
terminado==0.19.0
threadpoolctl==3.8.0
tiktoken==0.14.0
tokenizers==0.23.3
tomlkit==0.15.3
torch==2.10.0+cu128
torchaudio==2.10.0+cu128
torchvision==0.25.0+cu128
tornado==6.6.2
tqdm==4.70.2
traitlets==5.16.1
transformers==5.27.1
triton==3.6.0
trl==1.20.0
truststore==0.10.5
turbohtml==1.17.4
typer==0.29.4
typing-inspection==0.4.5
typing_extensions==4.16.0
tzdata==2026.6
uri-template==1.3.0
urllib3==2.8.1
wcwidth==0.9.6
webcolors==25.10.0
websocket-client==1.9.2
wheel==0.48.0
widgetsnbextension==4.0.16
xxhash==4.1.0
```

## vLLM runtime catalog

The signed vLLM image separately contains:

- vLLM `0.33.0`;
- PyTorch `2.14.0+cu130`;
- CUDA `13.0`, NCCL `2.30.7`;
- Transformers `5.20.2`;
- Hugging Face Hub `2.4.0`;
- compressed-tensors `0.17.0`;
- FlashInfer `0.7.2.post1`;
- Safetensors `0.8.0`;
- pip `25.1.1`.

The publication remediation also pins `dnspython==2.9.2`,
`msgpack==1.2.4`, `setuptools==80.10.2` and `urllib3==2.8.0`, removes two
unused internally inconsistent OpenTelemetry beta distributions, and passes
`python3 -m pip check`.

Optional acceleration packages not present in the general AI developer image
remain unqualified: bitsandbytes, FlashAttention, xFormers, DeepSpeed and
unreviewed Triton extensions.
