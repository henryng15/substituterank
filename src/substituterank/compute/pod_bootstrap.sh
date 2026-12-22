#!/usr/bin/env bash
# Pod environment for SubstituteRank jobs (E03 story 3.2). Run from the unpacked code folder on the pod.
# Python 3.12 via uv; the locked dependencies except torch; the newest torch CUDA build the host driver supports.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
cuda=$(nvidia-smi | grep -o 'CUDA Version: [0-9.]*' | awk '{print $3}')
major=${cuda%%.*}; minor=${cuda#*.}; minor=${minor%%.*}; v=$((major * 100 + minor))
if   [ "$v" -ge 1302 ]; then idx=cu132; tv=2.16.0    # same torch as the local lock
elif [ "$v" -ge 1300 ]; then idx=cu130; tv=2.14.1    # older drivers: newest build each supports; the log keeps it
elif [ "$v" -ge 1208 ]; then idx=cu128; tv=2.11.0    # first CUDA line with Blackwell (sm_120) kernels
elif [ "$v" -ge 1206 ]; then idx=cu126; tv=2.14.1
else echo "host CUDA $cuda is older than 12.6: no supported torch build" >&2; exit 3
fi
echo "host CUDA $cuda -> torch $tv+$idx"
uv venv -q -p 3.12 .venv-pod
. .venv-pod/bin/activate
uv export -q --frozen --no-dev --no-hashes --no-emit-project | grep -vE '^(torch|nvidia-|triton)' > /tmp/req.txt
uv pip install -q "torch==$tv" --index-url "https://download.pytorch.org/whl/$idx"
uv pip install -q -r /tmp/req.txt pytest pytest-socket
uv pip install -q --no-deps -e .
python -c "import torch; assert torch.cuda.is_available(), 'no CUDA'; print('torch', torch.__version__, torch.cuda.get_device_name(0))"
