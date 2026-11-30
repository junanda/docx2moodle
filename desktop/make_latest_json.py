"""Writes latest.json, the file installed apps read to find an update.

    python desktop/make_latest_json.py DIST VERSION BASE_URL

DIST holds the build artifacts of every OS, each update file next to its .sig file.
BASE_URL is where those files can be downloaded, e.g. the GitHub Release of the tag:
https://github.com/junanda/docx2moodle/releases/download/v1.1.0

Each kind of install gets the same kind of update: the updater looks for
`{os}-{arch}-{installer}` first, so an app installed from the .msi updates from the .msi.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Update file suffix → updater targets. The first target of each is the exact match;
# the plain `{os}-{arch}` one is for an app whose installer kind is not known.
TARGETS = {
    '-setup.exe': ['windows-x86_64-nsis', 'windows-x86_64'],
    '.msi': ['windows-x86_64-msi'],
    '.app.tar.gz': ['darwin-aarch64-app', 'darwin-aarch64'],  # only Apple silicon is built
    '.AppImage': ['linux-x86_64-appimage', 'linux-x86_64'],
    '.deb': ['linux-x86_64-deb'],
    '.rpm': ['linux-x86_64-rpm'],
}


def main(dist, version, base_url):
    platforms = {}
    for sig in sorted(Path(dist).rglob('*.sig')):
        print(f'found {sig.relative_to(dist)}')
        name = sig.name[:-len('.sig')]
        suffix = next((s for s in TARGETS if name.endswith(s)), None)
        if suffix is None:
            sys.exit(f'{sig}: not an update file this script knows')
        for target in TARGETS[suffix]:
            if target in platforms:
                sys.exit(f'{target}: two update files ({platforms[target]["url"]} and {name})')
            platforms[target] = {'signature': sig.read_text().strip(), 'url': f'{base_url.rstrip("/")}/{name}'}
    missing = [t for targets in TARGETS.values() for t in targets if t not in platforms]
    if missing:
        sys.exit(f'no update file for: {", ".join(missing)}')

    out = Path(dist) / 'latest.json'
    out.write_text(json.dumps({
        'version': version.lstrip('v'),
        'notes': 'Bug fixes and improvements. See the release page for details.',
        'pub_date': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'platforms': platforms,
    }, indent=2) + '\n')
    print(f'{out}: {len(platforms)} targets')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
