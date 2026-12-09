# SPDX-FileCopyrightText: 2026 Universidad Politécnica de Madrid (UPM) - CVAR-UPM
# SPDX-License-Identifier: BSD-3-Clause
"""Persist validated native ROS binaries and reconstruct their Pages tree."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

TARGETS = [(ros, arch) for ros in ('jazzy', 'lyrical') for arch in ('amd64', 'arm64')]
LATEST = re.compile(r'bpe-binary-latest-(\d+)-(\d+)\.zip')
OFFICIAL = re.compile(r'v\d+\.\d+\.\d+')


def run(*args):
    subprocess.run(args, check=True)


def api(endpoint):
    return json.loads(subprocess.check_output(['gh', 'api', endpoint], text=True))


def endpoint():
    return 'repos/' + os.environ['GITHUB_REPOSITORY'] + '/releases'


def releases():
    pages = json.loads(subprocess.check_output(
        ['gh', 'api', '--paginate', '--slurp', endpoint() + '?per_page=100'], text=True))
    return [r for page in pages for r in page if not r['draft'] and not r['prerelease']]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest(path, ros, arch, sha):
    with tarfile.open(path, 'r:gz') as archive:
        member = archive.extractfile('./BPE-BUILD-MANIFEST.txt')
        if member is None:
            raise ValueError(f'Missing manifest: {path}')
        content = member.read().decode()
        for line in (f'commit={sha}', f'ros={ros}', f'architecture={arch}', 'build_type=Release'):
            if line not in content.splitlines():
                raise ValueError(f'Invalid manifest: {path}: {line}')
    return content


def official_name(tag):
    return f'bpe-binary-{tag}.zip'


def store():
    ref, sha = os.environ['GITHUB_REF'], os.environ['GITHUB_SHA']
    latest = ref == 'refs/heads/main'
    if latest:
        release = api(endpoint() + '/latest')
        name = f"bpe-binary-latest-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}.zip"
    else:
        tag = ref.removeprefix('refs/tags/')
        if not OFFICIAL.fullmatch(tag):
            raise ValueError('Expected official release tag')
        release = api(endpoint() + '/tags/' + tag)
        name = official_name(tag)
    if release['draft'] or release['prerelease'] or release.get('immutable'):
        raise ValueError('An existing writable published release is required')
    if any(a['name'] == name for a in release['assets']):
        raise ValueError(f'Asset already exists: {name}')
    metadata = {'commit': sha, 'files': {}}
    with zipfile.ZipFile(name, 'w', compression=zipfile.ZIP_STORED) as bundle:
        for ros, arch in TARGETS:
            source = Path('binaries') / f'bpe-{ros}-{arch}-{sha}.tar.gz'
            target = f'{ros}/bpe-{ros}-{arch}.tar.gz'
            content = manifest(source, ros, arch, sha)
            metadata['files'][target] = {'sha256': digest(source.read_bytes()), 'manifest': content}
            bundle.write(source, target)
        bundle.writestr('manifest.json', json.dumps(metadata, indent=2) + '\n')
    old = [(r, a) for r in releases() for a in r['assets'] if LATEST.fullmatch(a['name'])] if latest else []
    if any(r.get('immutable') for r, _ in old):
        raise ValueError('Cannot remove old development assets on immutable release')
    run('gh', 'release', 'upload', release['tag_name'], name)
    for _, asset in old:
        run('gh', 'api', '-X', 'DELETE', endpoint() + '/assets/' + str(asset['id']))


def restore(tag, name, suffix):
    print(f'Restoring {name} from {tag}', flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        run('gh', 'release', 'download', tag, '--pattern', name, '--dir', tmp)
        with zipfile.ZipFile(Path(tmp) / name) as bundle:
            metadata = json.loads(bundle.read('manifest.json'))
            expected = {f'{ros}/bpe-{ros}-{arch}.tar.gz' for ros, arch in TARGETS}
            if set(metadata['files']) != expected or set(bundle.namelist()) != expected | {'manifest.json'} or len(bundle.namelist()) != 5:
                raise ValueError('Invalid binary bundle inventory')
            for ros, arch in TARGETS:
                filename = f'bpe-{ros}-{arch}.tar.gz'
                key = f'{ros}/{filename}'
                data = bundle.read(key)
                info = metadata['files'][key]
                if digest(data) != info['sha256']:
                    raise ValueError(f'Checksum mismatch: {key}')
                dest = Path('site/binary') / ros / suffix
                dest.mkdir(parents=True, exist_ok=True)
                path = dest / filename
                path.write_bytes(data)
                if manifest(path, ros, arch, metadata['commit']) != info['manifest']:
                    raise ValueError(f'Manifest mismatch: {key}')
                (dest / (filename + '.sha256')).write_text(f"{info['sha256']}  {filename}\n")
            for ros in ('jazzy', 'lyrical'):
                dest = Path('site/binary') / ros / suffix
                (dest / 'manifest.json').write_text(json.dumps({
                    'commit': metadata['commit'],
                    'files': {k.split('/')[1]: v for k, v in metadata['files'].items() if k.startswith(ros + '/')}
                }, indent=2) + '\n')


def pages():
    candidates = []
    for release in releases():
        tag = release['tag_name']
        for asset in release['assets']:
            name = asset['name']
            match = LATEST.fullmatch(name)
            if match:
                candidates.append((int(match[1]), int(match[2]), tag, name))
            elif OFFICIAL.fullmatch(tag) and name == official_name(tag):
                restore(tag, name, Path('releases') / tag)
    if candidates:
        _, _, tag, name = max(candidates)
        restore(tag, name, Path('latest'))
    else:
        print('No native development binaries published yet', flush=True)


if __name__ == '__main__':
    {'store': store, 'pages': pages}[sys.argv[1]]()
