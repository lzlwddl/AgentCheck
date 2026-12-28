"""Explicitly download two pinned upstream files for passive regression tests."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'tests/fixtures/autoresearch_upstream/manifest.json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New local source directory')
    args = parser.parse_args()
    destination = args.out.absolute()
    if '..' in args.out.parts or any(p.is_symlink() for p in (destination, *destination.parents)):
        parser.error('Use a direct path without .. or symlinks.')
    if destination.exists():
        parser.error('Output exists; choose a fresh directory.')
    manifest = json.loads(MANIFEST.read_text())
    destination.mkdir(parents=True, mode=0o700)
    completed = []
    try:
        for name, spec in manifest['files'].items():
            request = urllib.request.Request(spec['url'], headers={'User-Agent': 'AgentCheck-regression-fixture'})
            with urllib.request.urlopen(request, timeout=30) as response:
                content = response.read(spec['bytes'] + 1)
            if len(content) != spec['bytes'] or hashlib.sha256(content).hexdigest() != spec['sha256']:
                raise ValueError('Pinned source digest mismatch: ' + name)
            (destination / name).write_bytes(content)
            completed.append(name)
    except Exception as error:
        (destination / 'download-error.json').write_text(json.dumps({
            'completed': completed, 'error': str(error), 'commit': manifest['commit']}, indent=2) + '\n')
        parser.exit(1, str(error) + '\nPartial files retained at ' + str(destination) + '\n')
    (destination / 'provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'out': str(destination), 'commit': manifest['commit'],
                      'verified_files': completed, 'source_executed': False}, indent=2))


if __name__ == '__main__':
    main()
