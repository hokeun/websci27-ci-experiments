"""Repeat the Palmer Station package counts and reconstruct the released CSV from the archived species tables."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / 'sources'


def rows(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def identity(data, algorithm):
    return hashlib.new(algorithm.lower().replace('-', ''), data).hexdigest()


def verify_release_inputs():
    release = json.loads((SOURCES / 'release.json').read_text())
    files = {'data-raw/penguins.R': SOURCES / 'preparation-source.R',
             'inst/extdata/penguins_raw.csv': SOURCES / 'penguins_raw.csv',
             'inst/extdata/penguins.csv': ROOT / 'data/penguins.csv'}
    for name, path in files.items():
        record = release['released_files'][name]
        data = path.read_bytes()
        if len(data) != record['bytes'] or identity(data, 'sha256') != record['sha256']:
            raise ValueError(f'Release file differs: {name}')


def verify_archive_inputs():
    records = rows(SOURCES / 'archive-bindings.csv')
    expected = {(species, role) for species in ('adelie', 'gentoo', 'chinstrap')
                for role in ('preparation', 'vignette')}
    if len(records) != len(expected) or {(r['species'], r['role']) for r in records} != expected:
        raise ValueError('Incomplete archive bindings')
    for r in records:
        data = (SOURCES / r['file']).read_bytes()
        if (len(data) != int(r['registered_bytes']) or
            identity(data, r['registered_algorithm']) != r['registered_digest'] or
            identity(data, 'sha256') != r['input_sha256']):
            raise ValueError(f'Archive checksum differs: {r["package"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='new or empty directory for the package counts and archive comparison')
    destination = parser.parse_args().output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise SystemExit('Choose an empty output directory.')
    verify_archive_inputs()
    package = destination / 'package'
    archive = destination / 'archive'
    curated = ROOT / 'data/penguins.csv'
    # This process derives and hashes the native-order CSV before it opens any package table.
    subprocess.run(['Rscript', '--vanilla', str(ROOT / 'archive_replay.R'), str(SOURCES),
                    str(curated), str(archive)], check=True)
    for name in ['native-order-digest.csv', 'traced-row.csv']:
        if rows(archive / name) != rows(ROOT / 'native-order-run' / name):
            raise ValueError(f'Native-order reconstruction differs from the recorded {name}')
    verify_release_inputs()
    subprocess.run(['Rscript', '--vanilla', str(ROOT / 'palmer_replay.R'), str(curated),
                    str(package)], check=True)

    values = ['package_version', 'input_sha256', 'rows', 'columns', 'complete_rows',
              'incomplete_rows', 'missing_cells']
    actual = rows(package / 'receipt.csv')[0]
    expected = rows(ROOT / 'package-run/receipt.csv')[0]
    if any(actual[k] != expected[k] for k in values):
        raise ValueError('Released CSV measurement differs from the dated package receipt')
    for name in ['comparison.csv', 'field-comparison.csv']:
        if rows(archive / name) != rows(ROOT / 'archive-run' / name):
            raise ValueError(f'Archive replay differs from dated {name}')
    for result in rows(archive / 'comparison.csv'):
        scope = result['scope']
        derived = (archive / f'{scope}-curated.csv').read_bytes()
        if derived != curated.read_bytes():
            raise ValueError(f'{scope} differs from the released CSV byte for byte')
        for detail in ['raw-fields', 'differences']:
            name = f'{scope}-{detail}.csv'
            if rows(archive / name) != rows(ROOT / 'archive-run' / name):
                raise ValueError(f'Archive detail differs from the dated {name}')
    print('In their native order the three archive tables reproduce the complete released CSV byte for byte. '
          'The separate keyed comparison and package counts also match.')


if __name__ == '__main__':
    main()
