"""Pin the two non-personal ASR assets and verify before packaging."""

import hashlib
import os
import shutil
import sys
from pathlib import Path

import requests

repo = "https://huggingface.co/csukuangfj/sherpa-onnx-paraformer-zh-2024-03-09/resolve/906992d326ebf0c5171cde675aa0902be9e5bc6c/"
files = {
    "model.int8.onnx": "90bc03034ae1bef9575f8cc798cd1519c8be8aa9e8b458a033e32017ff4d584c",
    "tokens.txt": "6c0e3b35cece259829e6cb5b8d90d13db88f61ea3a2953d11898e4b2bfd7a2e2",
}
out = Path(".cache/asr")
out.mkdir(exist_ok=True, parents=True)


def fetch(out, repo, files):
    out.mkdir(exist_ok=True, parents=True)
    for name, digest in files.items():
        f = out / name
        if not f.exists():
            tmp = f.with_suffix(".partial")
            index = 2 if out.name == "asr-en" else 1
            if len(sys.argv) > index:
                shutil.copyfile(Path(sys.argv[index]) / name, tmp)
            else:
                with (
                    requests.get(repo + name, stream=True, timeout=(10, 120)) as r,
                    tmp.open("wb") as stream,
                ):
                    r.raise_for_status()
                    for b in r.iter_content(1024 * 1024):
                        stream.write(b)
            if hashlib.file_digest(tmp.open("rb"), "sha256").hexdigest() != digest:
                raise ValueError(name + " checksum failed")
            os.replace(tmp, f)
        if hashlib.file_digest(f.open("rb"), "sha256").hexdigest() != digest:
            raise ValueError(name + " checksum failed")
        print(f, digest)


fetch(out, repo, files)
fetch(
    Path(".cache/asr-en"),
    "https://huggingface.co/csukuangfj/sherpa-onnx-zipformer-ctc-en-2023-10-02/resolve/8e701d9a182a8e54d79078351485f187989de40b/",
    {
        "model.int8.onnx": "dc67cb957de8685201fe6a2858fe9f82ed8c8b5799742fbec564bc0889b57be8",
        "tokens.txt": "49e3c2646595fd907228b3c6787069658f67b17377c60aeb8619c4551b2316fb",
    },
)
