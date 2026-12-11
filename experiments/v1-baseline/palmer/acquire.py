"""Fetch public evidence for the supplemental Palmer case into a new directory."""
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

PREPARATION = 'fb25be2e911234f04ca03689026b40d0f437a270'
REPLICA = '87e48f461293e12694cda52058d7e0897b3bb593'
PACKAGE_SHA256 = 'f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93'
VIGNETTE = 'https://allisonhorst.github.io/palmerpenguins/articles/intro.html'
SPECIES = [
    ('adelie', 219, '002f3893385f710df69eeebe893144ff',
     ((3, 'abc50eed9138b75f54eaada0841b9b86'), (5, '98b16d7d563f265cb52372c8ca99e60f'))),
    ('gentoo', 220, 'e03b43c924f226486f2f0ab6709d2381',
     ((3, '2b1cff60f81640f182433d23e68541ce'), (5, '7fca67fb28d56ee2ffa3d9370ebda689'))),
    ('chinstrap', 221, 'fe853aa8f7a59aa84cdd3197619ef462',
     ((2, '409c808f8fc9899d02401bdb04580af7'), (6, 'c14dfcfada8ea13a17536e73eb6fbe9e'))),
]


def digest(data, algorithm='sha256'):
    return hashlib.new(algorithm.lower().replace('-', ''), data).hexdigest()


def git_blob(data):
    return digest(f'blob {len(data)}\0'.encode() + data, 'sha1')


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def fetch(label, url, receipts, required=True):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'response'
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        req = subprocess.run(['curl', '-sSL', '--max-time', '40', '--max-filesize', '12000000',
                              '--output', str(path), '--write-out',
                              '%{response_code}\n%{content_type}', url],
                             capture_output=True, text=True)
        body = path.read_bytes() if path.exists() else b''
        status, _, media = req.stdout.partition('\n')
        receipts.append(dict(source=label, url=url, requested_utc=stamp, http=status or '000',
                             media_type=media, bytes=len(body), sha256=digest(body),
                             curl_exit=req.returncode))
    if required and (req.returncode or status != '200'):
        raise ValueError(f'{label} unavailable (curl {req.returncode}, HTTP {status})')
    return body


def registry(number, rev, doi, entity, receipts):
    base = 'https://pasta.lternet.edu/package'
    table = f'{base}/data/eml/knb-lter-pal/{number}/{rev}/{entity}'
    metadata = f'{base}/metadata/eml/knb-lter-pal/{number}/{rev}'
    q = urlencode(dict(q=f'resourceMap:"doi:10.6073/pasta/{doi}"',
                       fl='id,checksumAlgorithm,checksum,size,resourceMap', rows=10, wt='json'))
    body = fetch(f'DataONE {number}.{rev}', 'https://cn.dataone.org/cn/v2/query/solr/?' + q, receipts)
    docs = {r['id']: r for r in json.loads(body)['response']['docs']}
    return docs[table], docs[metadata]


def matches(data, record):
    return len(data) == record['size'] and digest(data, record['checksumAlgorithm']) == record['checksum']


def collect(out, receipts):
    release = fetch('CRAN 0.1.1', 'https://cran.r-project.org/src/contrib/palmerpenguins_0.1.1.tar.gz', receipts)
    with tarfile.open(fileobj=io.BytesIO(release), mode='r:gz') as archive:
        curated = archive.extractfile('palmerpenguins/inst/extdata/penguins.csv').read()
        raw = archive.extractfile('palmerpenguins/inst/extdata/penguins_raw.csv').read()
        description = archive.extractfile('palmerpenguins/DESCRIPTION').read().decode()
    if digest(curated) != PACKAGE_SHA256 or 'Version: 0.1.1\n' not in description:
        raise ValueError('Unexpected CRAN release')
    mirror = fetch('CRAN tag CSV', 'https://raw.githubusercontent.com/cran/palmerpenguins/0.1.1/inst/extdata/penguins.csv', receipts)
    if mirror != curated:
        raise ValueError('CRAN archive and tag differ')
    tree = fetch('author commit tree', f'https://api.github.com/repos/allisonhorst/palmerpenguins/git/trees/{PREPARATION}?recursive=1', receipts)
    entries = {r['path']: r['sha'] for r in json.loads(tree)['tree']}
    prep = fetch('release-period preparation', f'https://raw.githubusercontent.com/allisonhorst/palmerpenguins/{PREPARATION}/data-raw/penguins.R', receipts)
    blobs = {'inst/extdata/penguins.csv': curated, 'inst/extdata/penguins_raw.csv': raw, 'data-raw/penguins.R': prep}
    if any(entries[path] != git_blob(content) for path, content in blobs.items()):
        raise ValueError('Preparation source or output identity failed')
    (out / 'penguins_raw.csv').write_bytes(raw)
    intro = fetch('vignette', VIGNETTE, receipts)
    (out / 'preparation-source.R').write_bytes(prep)
    bindings, rights = [], []
    replica_base = f'https://hub.datalad.org/edu/penguins/media/commit/{REPLICA}'
    for name, number, entity, versions in SPECIES:
        table_copy = fetch(f'public archived {name} table', f'{replica_base}/{name}/table_{number}.csv', receipts)
        cited_rev = versions[1][0]
        eml = fetch(f'public archived {name} EML', f'{replica_base}/{name}/knb-lter-pal.{number}.{cited_rev}.xml', receipts)
        for role, (rev, doi) in zip(['preparation', 'vignette'], versions):
            if doi.encode() not in (prep if role == 'preparation' else intro):
                raise ValueError(f'{name} {role} has unexpected DOI')
            data_reg, eml_reg = registry(number, rev, doi, entity, receipts)
            direct = fetch(f'direct EDI {number}.{rev}', data_reg['id'], receipts, required=False)
            direct_matches = matches(direct, data_reg)
            copy_matches = matches(table_copy, data_reg)
            if direct_matches or copy_matches:
                source = 'direct EDI' if direct_matches else 'public DataLad copy'
                retained = direct if direct_matches else table_copy
                file = f'{name}-{digest(retained)[:12]}.csv'
                (out / file).write_bytes(retained)
            else:
                source, file = 'unrecovered', ''
            bindings.append(dict(species=name, role=role, package=f'knb-lter-pal.{number}.{rev}',
                                 doi=f'10.6073/pasta/{doi}', entity_uri=data_reg['id'],
                                 registered_algorithm=data_reg['checksumAlgorithm'],
                                 registered_digest=data_reg['checksum'], registered_bytes=data_reg['size'],
                                 direct_http=receipts[-1]['http'], direct_matches=direct_matches,
                                 public_copy_matches=copy_matches, used_source=source, file=file,
                                 input_sha256=digest(retained) if file else ''))
            if role == 'vignette':
                if not matches(eml, eml_reg):
                    raise ValueError('The mirrored EML does not match DataONE')
                root = ET.fromstring(eml)
                rights_node = root.find('.//intellectualRights')
                statement = ' '.join(' '.join(rights_node.itertext()).split()) if rights_node is not None else ''
                rights.append(dict(package=f'knb-lter-pal.{number}.{rev}', eml_uri=eml_reg['id'],
                                   source_sha256=digest(eml), registered_digest=eml_reg['checksum'],
                                   intellectual_rights=statement))
    write_csv(out / 'archive-bindings.csv', bindings)
    write_csv(out / 'archive-rights.csv', rights)
    manifest = dict(release='0.1.1', release_author_commit=PREPARATION, public_replica_commit=REPLICA,
                    published=re.search(r'^Date/Publication: (.*)$', description, re.M)[1],
                    package_license=re.search(r'^License: (.*)$', description, re.M)[1],
                    released_files={p: dict(sha256=digest(data), bytes=len(data), git_blob=git_blob(data))
                                    for p, data in blobs.items()})
    (out / 'release.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 acquire.py NEW_OUTPUT_DIRECTORY')
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=False)
    ledger = []
    try:
        collect(target, ledger)
    finally:
        if ledger:
            write_csv(target / 'requests.csv', ledger)
