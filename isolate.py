"""Offline isolation and local-directory write sandbox for audio-stem-split."""
import os, sys, hashlib, json
from pathlib import Path

D = Path(__file__).resolve().parent
R = 44100


def extended(p):
    p = os.path.abspath(p)
    return Path('\\\\?\\' + p if os.name == 'nt' and len(p) > 225 and not p.startswith('\\\\') else p)


def sha(p):
    p = extended(p)
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def dump(p, x):
    Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False), 'utf8')


def read(p):
    return json.loads(Path(p).read_text('utf-8-sig'))


sys.dont_write_bytecode = True
for k in (
    'TEMP TMP TMPDIR HOME USERPROFILE PIP_CACHE_DIR XDG_CACHE_HOME HF_HOME '
    'TORCH_HOME NUMBA_CACHE_DIR CUDA_CACHE_PATH MPLCONFIGDIR TORCHINDUCTOR_CACHE_DIR '
    'TRITON_CACHE_DIR APPDATA LOCALAPPDATA MODELSCOPE_CACHE UV_CACHE_DIR'
).split():
    p = D / ('tmp' if k.startswith(('TEMP', 'TMP')) else 'cache/' + k)
    p.mkdir(parents=True, exist_ok=True)
    os.environ[k] = str(p)

os.environ.update(
    PYTHONNOUSERSITE='1',
    PYTHONDONTWRITEBYTECODE='1',
    PYTHONUTF8='1',
    OMP_NUM_THREADS='4',
    OPENBLAS_NUM_THREADS='2',
    HF_HUB_OFFLINE='1',
    HF_HUB_DISABLE_TELEMETRY='1',
    DO_NOT_TRACK='1',
    GRADIO_ANALYTICS_ENABLED='False',
    WANDB_DISABLED='true',
    TRANSFORMERS_OFFLINE='1',
    PIP_DISABLE_PIP_VERSION_CHECK='1',
    PIP_CONFIG_FILE=os.devnull,
)


def guard(event, a):
    if event in (
        'socket.connect',
        'socket.sendto',
        'socket.getaddrinfo',
        'socket.gethostbyname',
        'socket.gethostbyaddr',
    ):
        raise PermissionError('Offline only')
    if (
        event == 'open'
        and isinstance(a[0], str)
        and a[2] & (os.O_CREAT | os.O_WRONLY | os.O_RDWR | os.O_TRUNC)
        and a[0].lower() not in ('nul', '\\\\.\\nul', '/dev/null')
    ):
        if not Path(a[0]).resolve().is_relative_to(D):
            raise PermissionError('Outside skill directory: ' + a[0])


sys.addaudithook(guard)
