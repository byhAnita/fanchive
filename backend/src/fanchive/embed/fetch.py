"""Download a model's files and refuse any whose SHA-256 is not the pinned one.

`fanchive models fetch NAME`. Files land in <models_dir>/<name>/<path>; a file
already there with the right hash is not downloaded again. A download goes to a
`.part` file first and is renamed only after its hash matched, so a cut or
tampered download never sits where the encoder will look.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from fanchive.embed.specs import ModelFile, ModelSpec

CHUNK = 1 << 20
USER_AGENT = "fanchive (model download)"


class ModelFetchError(Exception):
    pass


def model_dir(models_dir: Path, spec: ModelSpec) -> Path:
    return models_dir / spec.name


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def missing_files(models_dir: Path, spec: ModelSpec) -> list[ModelFile]:
    """Files that are absent or have the wrong size (hashing 2 GB on every load is slow;
    the hash was checked when the file was written)."""
    base = model_dir(models_dir, spec)
    return [
        f
        for f in spec.files
        if not (base / f.path).is_file() or (base / f.path).stat().st_size != f.size
    ]


def fetch_model(spec: ModelSpec, models_dir: Path, client: httpx.Client) -> list[str]:
    """Download what is missing; return the paths fetched. Raises ModelFetchError."""
    base = model_dir(models_dir, spec)
    fetched = []
    for file in spec.files:
        target = base / file.path
        if target.is_file() and file_sha256(target) == file.sha256:
            continue
        _download(client, spec.url(file), target, file)
        fetched.append(file.path)
    return fetched


def _download(client: httpx.Client, url: str, target: Path, file: ModelFile) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    try:
        with client.stream("GET", url, headers={"User-Agent": USER_AGENT}) as response:
            if response.status_code != 200:
                raise ModelFetchError(f"{file.path}: HTTP {response.status_code}")
            with part.open("wb") as fh:
                for block in response.iter_bytes(CHUNK):
                    digest.update(block)
                    fh.write(block)
        if digest.hexdigest() != file.sha256:
            raise ModelFetchError(
                f"{file.path}: sha256 {digest.hexdigest()}, pinned {file.sha256}; file refused"
            )
        part.replace(target)
    except (httpx.HTTPError, OSError) as exc:
        raise ModelFetchError(f"{file.path}: {exc}") from exc
    finally:
        part.unlink(missing_ok=True)
