"""Fetch a pinned, hash-checked public checkpoint, never patient data."""
import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request

COMMIT = '01faeadf72329057caa9bc749529449820e689c0'
BASE = f'https://raw.githubusercontent.com/EranZvuloni/DeepHHF/{COMMIT}/'
ASSETS = {
    'model_state.pth': ('model/model_state.pth', 'faa8ae3f3416d270f09513add85018f5bfbeb84dd9d1744af011b51eb26bc152'),
    'Holter_4623.npz': ('data/Holter_4623.npz', '563418cad8bcc87207a10312fc700fb99cea38be7482bc44ba1f202ae60118cd'),
    'Holter_33217.npz': ('data/Holter_33217.npz', 'c011ce2dcdead445bbb958625e84bc0eb470b902f0502557b795f26f613a78a3'),
}


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def get_asset(name):
    relative, expected = ASSETS[name]
    fixture = Path(__file__).resolve().parents[1] / 'tests' / 'data' / name
    if fixture.exists():
        if digest(fixture) != expected:
            raise RuntimeError('公开示例文件 SHA256 不匹配。')
        return fixture
    cache = Path(os.environ.get('DEEPHHF_CACHE', str(Path.home()/'.cache'/'longevity-skills'/'deephhf'/COMMIT)))
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / name
    if target.exists():
        if digest(target) != expected:
            raise RuntimeError(f'缓存 {name} SHA256 不匹配，请删除该缓存后重试。')
        return target
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as output:
            temporary = Path(output.name)
            with urllib.request.urlopen(BASE + relative, timeout=60) as response:
                while chunk := response.read(1024*1024):
                    output.write(chunk)
        if digest(temporary) != expected:
            raise RuntimeError(f'下载的 {name} SHA256 不匹配。')
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target
