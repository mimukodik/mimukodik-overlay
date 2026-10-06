#!/usr/bin/env python3
"""Metadata-only animation catalog; Python 3.9+, standard library, no asset installation.

CLI (JSON on stdout, error messages capped at 1000 characters; exit 0 success, 2 invalid input/data,
3 network/source failure):
  catalog.py search --query 'marker highlight text' --source hyperframes --limit 3
  catalog.py search --used yes --limit 10
  catalog.py show hyperframes:component:inline-highlight
  catalog.py sources
  catalog.py refresh [--source hyperframes|animate-css|motion-primitives]
  catalog.py validate
  catalog.py check-usage [--root REPO_ROOT]
  catalog.py html --out PATH [--source SOURCE]
  catalog.py import-translations --file TRANSLATIONS.json
  catalog.py mark-used ID --file REPO_PATH --function NAME --relationship adapted|inspired --detail TEXT
Use --catalog PATH before the subcommand to read/write a separate snapshot.
Refresh pins every source read to one Git commit, validates the full replacement,
retains local usage/notes and retired used records, and replaces the file atomically.
Search is offline accent-insensitive Latin lexical ranking, OR across distinct query terms, AND
across filters, score descending then stable ID ascending; never an LLM/network call.
No query means filtered browse. No matches is a successful empty result.
Malformed nested data is rejected as CatalogError. Verified iframe targets use
visual.url; optional embed.url must equal it, and motion proof matches that URL
ignoring fragments. Saved stale proof is retained but suppressed for presentation.
"""
import argparse
import concurrent.futures
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / 'assets/catalog/catalog.json'
SOURCE_FILE = ROOT / 'assets/catalog/sources.json'
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]*$')
SHA = re.compile(r'^[0-9a-f]{40}$')
KINDS = {'block', 'component', 'example', 'css', 'react'}
COMPATIBILITY = {'adapt-live', 'css-live', 'port-react'}
MAX_BYTES = 8 * 1024 * 1024
VIDEO_ROLES = {'caption', 'title', 'opening', 'background', 'transition', 'highlight', 'callout', 'data', 'overlay', 'cursor', 'scene'}
MOTION_VIDEO = {
    'animated-background': ('highlight', 'A sliding background marks the active owned card or label during a video demonstration.'),
    'animated-group': ('opening', 'Coordinated entrance for title/card elements.'),
    'animated-number': ('data', 'Animated statistic in a proof card.'),
    'border-trail': ('highlight', 'Moving border emphasizes an owned card.'),
    'cursor': ('cursor', 'Visible animated pointer during a demonstration.'),
    'infinite-slider': ('background', 'Looping visual strip behind a scene.'),
    'sliding-number': ('data', 'Rolling statistic change in a proof card.'),
    'spinning-text': ('title', 'Rotating title or short label.'),
    'spotlight': ('highlight', 'Scripted moving spotlight emphasizes a target.'),
    'text-effect': ('caption', 'Animated caption or headline entrance.'),
    'text-loop': ('title', 'Cycle title phrases during a scene.'),
    'text-morph': ('transition', 'Morph headline wording between two states.'),
    'text-roll': ('caption', 'Rolling caption text entrance.'),
    'text-scramble': ('title', 'Scrambled title resolves to readable words.'),
    'text-shimmer': ('highlight', 'Moving shimmer emphasizes title words.'),
    'text-shimmer-wave': ('highlight', 'A travelling shimmer accents a title.'),
    'transition-panel': ('transition', 'Transition between two owned scene/card states.'),
}
MOTION_WORDS = re.compile(r'animat|motion|reveal|entrance|exit|transition|fade|slide|slid|shimmer|puls|drift|loop|grow|bounce|pop|scale|wipe|typewriter|typing|typed|morph|draw|boil|shake|spin|rotat|zoom|sweep|flow|stream|stagger|count|spark|scrambl|cut|glitch|swirl|float|camera|lift|rising|fall|flicker|warp|flip|move|moving|peel|bloom|expand|snap|drop|swing|spring|ripple|burst|assemble|assembly|progress|glide|jitter|walk|fly |flies|roll|orbit|scroll|wave|descend|accelerat|arrive|travell|travels|emerge|dissolv|tween|resolves|kinetic|vfx|multi-scene', re.I)


class CatalogError(ValueError):
    pass


class SourceError(Exception):
    pass


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise CatalogError('cannot read JSON %s: %s' % (path, error)) from error


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise CatalogError('%s must be a nonempty string' % label)
    return value


def object_value(value, label):
    if not isinstance(value, dict):
        raise CatalogError('%s must be an object' % label)
    return value


def choice(value, allowed, label):
    if not isinstance(value, str) or value not in allowed:
        raise CatalogError('invalid %s' % label)
    return value


def finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def optional_proof_fields(proof, label):
    object_value(proof, label)
    for key in ('title', 'payload', 'url', 'heading', 'named'):
        if key in proof and not isinstance(proof[key], str):
            raise CatalogError('%s.%s must be a string' % (label, key))
    for key in ('moving', 'identity', 'ready', 'advancing'):
        if key in proof and not isinstance(proof[key], bool):
            raise CatalogError('%s.%s must be boolean' % (label, key))
    for key in ('duration', 'first_time', 'second_time'):
        if key in proof and not finite_number(proof[key]):
            raise CatalogError('%s.%s must be finite numeric' % (label, key))
    if 'example_panels' in proof and (type(proof['example_panels']) is not int or not finite_number(proof['example_panels']) or proof['example_panels'] < 0):
        raise CatalogError('%s.example_panels must be a nonnegative integer' % label)
    if 'url' in proof:
        url(proof['url'])
    return proof


def native_payload(record, value):
    text(value, 'browser.payload')
    try:
        parsed = urllib.parse.urlsplit(urllib.parse.urljoin('https://hyperframes.heygen.com', value))
    except ValueError as error:
        raise CatalogError('invalid native payload URL') from error
    expected = '/public/catalog/%ss/%s.json' % (record['kind'], record['name'])
    if parsed.scheme != 'https' or parsed.netloc != 'hyperframes.heygen.com' or parsed.path != expected or parsed.query or parsed.fragment:
        raise CatalogError('native demo needs exact official item payload')
    return value


def strings(value, label):
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise CatalogError('%s must be an array of nonempty strings' % label)
    return value


def url(value):
    text(value, 'URL')
    try:
        parsed = urllib.parse.urlsplit(value)
        # Accessing port also detects malformed/non-numeric/out-of-range ports.
        parsed.port
    except ValueError as error:
        raise CatalogError('invalid URL: %s' % value) from error
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
        raise CatalogError('expected an HTTPS URL: %s' % value)
    return value


def relative_file(value):
    text(value, 'file path')
    parts = value.split('/')
    if value.startswith('/') or '\\' in value or any(x in {'.', '..'} for x in parts) or not parts or any(not x for x in parts):
        raise CatalogError('unsafe file path: %s' % value)
    return value


def validate_sources(sources):
    if not isinstance(sources, list) or not sources:
        raise CatalogError('sources must be a nonempty array')
    seen = set()
    for source in sources:
        if not isinstance(source, dict):
            raise CatalogError('source must be an object')
        for key in ('id', 'name', 'repository', 'manifest', 'license_path', 'adapter', 'scope', 'compatibility_note'):
            text(source.get(key), 'source.' + key)
        if source['id'] in seen or not NAME.fullmatch(source['id']):
            raise CatalogError('duplicate or invalid source ID')
        seen.add(source['id'])
        if source['adapter'] not in {'hyperframes', 'animate-css', 'motion-primitives'}:
            raise CatalogError('unknown adapter')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', source['repository']):
            raise CatalogError('invalid repository')
        relative_file(source['manifest']); relative_file(source['license_path'])
        strings(source.get('aliases'), 'aliases')
        for alias in source['aliases']:
            url(alias)
        license_info = object_value(source.get('license'), 'source.license')
        for key in ('id', 'notice', 'check'):
            text(license_info.get(key), 'license.' + key)
        choice(license_info.get('access'), {'permissive', 'conditional'}, 'license access')
    return sources


def content_hash(record):
    return hashlib.sha256(json.dumps([record['description'], record['video_reason']], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def visual_fingerprint(record):
    return hashlib.sha256(json.dumps([record.get('catalog_url'), record['preview_urls']], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def integration_state(record):
    return 'adapted' if any(use['relationship'] == 'adapted' for use in record['usage']) else 'inspired' if record['usage'] else 'none'


def usable_record(record, revision):
    """Suppress stale presentation claims; original evidence remains saved on disk."""
    result = copy.deepcopy(record)
    result['integration_state'] = integration_state(record)
    result['description_hash'] = content_hash(record)
    result['localization'] = {language: value for language, value in result.get('localization', {}).items() if value['source_hash'] == content_hash(record)}
    for link in result.get('visual_links', []):
        if link['revision'] != revision or link['target_fingerprint'] != visual_fingerprint(record):
            link['status'] = 'unverified'
            link['evidence'] = 'Target or source revision changed; repeat link audit.'
            if 'embed' in link:
                link['embed']['status'] = 'unverified'
                link['embed']['evidence'] = 'Target or source revision changed; repeat nested embed audit.'
    return result


def validate(data):
    """Shared version-1 schema, used by adapters, CLI reads and refresh writes."""
    try:
        json.dumps(data, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise CatalogError('catalog must contain finite JSON values') from error
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data.get('schema_version') != 1:
        raise CatalogError('expected schema_version 1')
    sources = validate_sources(data.get('sources'))
    by_source = {s['id']: s for s in sources}
    revisions = data.get('revisions')
    if not isinstance(revisions, dict) or set(revisions) != set(by_source):
        raise CatalogError('revisions must cover exactly the catalog sources')
    for revision in revisions.values():
        if not isinstance(revision, str) or not SHA.fullmatch(revision):
            raise CatalogError('source revision must be a Git SHA')
    if not isinstance(data.get('records'), list):
        raise CatalogError('records must be an array')
    seen = set()
    for record in data['records']:
        if not isinstance(record, dict):
            raise CatalogError('record must be an object')
        for key in ('id', 'source_id', 'name', 'kind', 'title', 'description', 'description_origin', 'compatibility'):
            text(record.get(key), 'record.' + key)
        if record['source_id'] not in by_source or record['kind'] not in KINDS:
            raise CatalogError('invalid record source/kind')
        if not NAME.fullmatch(record['name']):
            raise CatalogError('invalid record name')
        expected_id = '%s:%s:%s' % (record['source_id'], record['kind'], record['name'])
        if record['id'] != expected_id or record['id'] in seen:
            raise CatalogError('duplicate or inconsistent stable ID')
        seen.add(record['id'])
        if record['compatibility'] not in COMPATIBILITY or not isinstance(record.get('available'), bool):
            raise CatalogError('invalid compatibility/availability')
        for key in ('tags', 'dependencies', 'notes', 'video_roles'):
            strings(record.get(key), key)
        if not record['video_roles'] or not set(record['video_roles']) <= VIDEO_ROLES:
            raise CatalogError('record needs valid video roles')
        text(record.get('video_reason'), 'video_reason')
        for key in ('metadata_url', 'source_url'):
            url(record.get(key))
        if 'catalog_url' in record:
            url(record['catalog_url'])
        for key in ('download_urls', 'preview_urls'):
            strings(record.get(key), key)
            for link in record[key]:
                url(link)
        if not record['download_urls']:
            raise CatalogError('record needs a download URL')
        if not isinstance(record.get('usage'), list):
            raise CatalogError('usage must be an array')
        for use in record['usage']:
            if not isinstance(use, dict):
                raise CatalogError('usage entry must be an object')
            relative_file(use.get('file'))
            for key in ('function', 'relationship', 'detail'):
                text(use.get(key), 'usage.' + key)
            if use['relationship'] not in {'adapted', 'inspired'}:
                raise CatalogError('invalid usage relationship')
        if 'localization' in record:
            translations = record['localization']
            if not isinstance(translations, dict) or not set(translations) <= {'hu', 'en'}:
                raise CatalogError('invalid localization languages')
            for translation in translations.values():
                if not isinstance(translation, dict):
                    raise CatalogError('localization must be an object')
                text(translation.get('description'), 'localized description')
                if not isinstance(translation.get('source_hash'), str) or not re.fullmatch(r'[a-f0-9]{64}', translation['source_hash']):
                    raise CatalogError('localization needs source_hash')
        if 'visual_links' in record:
            if not isinstance(record['visual_links'], list):
                raise CatalogError('visual_links must be an array')
            for visual in record['visual_links']:
                object_value(visual, 'visual link')
                choice(visual.get('status'), {'verified', 'invalid', 'unverified', 'restricted'}, 'visual link status')
                choice(visual.get('kind'), {'image', 'video', 'demo', 'picker'}, 'visual link kind')
                if not isinstance(visual.get('target_fingerprint'), str) or not re.fullmatch(r'[a-f0-9]{64}', visual['target_fingerprint']):
                    raise CatalogError('visual link needs target_fingerprint')
                url(visual.get('url'))
                text(visual.get('evidence'), 'visual evidence')
                if 'final_url' in visual:
                    url(visual['final_url'])
                if visual.get('revision') == revisions[record['source_id']] and visual['target_fingerprint'] == visual_fingerprint(record) and visual['url'] not in ([record['catalog_url']] if 'catalog_url' in record else []) + record['preview_urls']:
                    raise CatalogError('visual URL is not a record target')
                if 'browser' in visual:
                    optional_proof_fields(visual['browser'], 'browser proof')
                if record['source_id'] == 'hyperframes' and visual['kind'] == 'demo' and visual['status'] == 'verified':
                    proof = visual.get('browser', {})
                    optional_proof_fields(proof, 'browser proof')
                    native_payload(record, proof.get('payload'))
                    if not all(key in proof for key in ('duration', 'first_time', 'second_time')) or proof['duration'] <= 0 or proof['first_time'] == proof['second_time']:
                        raise CatalogError('native demo needs matching browser playback proof')
                if 'embed' in visual:
                    embed = visual['embed']
                    object_value(embed, 'embed')
                    choice(embed.get('status'), {'verified', 'unverified', 'restricted'}, 'embed status')
                    if embed.get('method') != 'iframe':
                        raise CatalogError('invalid embed method')
                    text(embed.get('evidence'), 'embed evidence')
                    if 'url' in embed:
                        url(embed['url'])
                        if embed['url'] != visual['url']:
                            raise CatalogError('embed URL must equal audited visual URL')
                    if 'proof' in embed:
                        optional_proof_fields(embed['proof'], 'embed proof')
                    if embed['status'] == 'verified':
                        proof = optional_proof_fields(embed.get('proof'), 'embed proof')
                        url(proof.get('url'))
                        if proof.get('moving') is not True or proof['url'].split('#')[0] != visual['url'].split('#')[0]:
                            raise CatalogError('embed needs matching nested motion proof')
                        if record['source_id'] == 'animate-css' and proof.get('named') != record['name']:
                            raise CatalogError('embed needs exact named picker proof')
                        if record['source_id'] == 'motion-primitives' and (record['name'].replace('-', ' ') not in proof.get('heading', '').lower().replace('-', ' ') or type(proof.get('example_panels')) is not int or proof['example_panels'] < 1):
                            raise CatalogError('embed needs exact component example proof')
                if not isinstance(visual.get('revision'), str) or not SHA.fullmatch(visual['revision']):
                    raise CatalogError('visual link needs revision')
        metadata = record.get('metadata')
        if not isinstance(metadata, dict):
            raise CatalogError('metadata must be an object')
        if 'duration' in metadata and (not finite_number(metadata['duration']) or metadata['duration'] < 0):
            raise CatalogError('invalid duration')
        if 'dimensions' in metadata:
            dims = metadata['dimensions']
            if not isinstance(dims, dict) or any(not finite_number(dims.get(k)) or dims[k] <= 0 for k in ('width', 'height')):
                raise CatalogError('invalid dimensions')
    return data


def fetch_text(link):
    """Bounded HTTP read; no asset URLs are passed here by the adapters."""
    request = urllib.request.Request(link, headers={'User-Agent': 'screencast-catalog/1', 'Accept': 'application/json,text/plain'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise SourceError('response exceeds metadata byte limit: ' + link)
            return body.decode('utf-8')
    except (OSError, UnicodeError, urllib.error.URLError) as error:
        raise SourceError('metadata fetch failed for %s: %s' % (link, error)) from error


def fetch_json(link, fetch):
    try:
        return json.loads(fetch(link))
    except ValueError as error:
        raise SourceError('invalid source JSON: ' + link) from error


def raw_base(source, revision):
    return 'https://raw.githubusercontent.com/%s/%s/' % (source['repository'], revision)


def items_of(manifest):
    if not isinstance(manifest, dict) or not isinstance(manifest.get('items'), list) or not manifest['items']:
        raise CatalogError('manifest needs a nonempty items array')
    return manifest['items']


def json_identity(value):
    """Finite JSON value identity, with boolean distinct from number at every depth.

    Object key order is irrelevant; array order matters. JSON has one number type,
    so equal numeric values (1/1.0, 0/-0.0) agree without changing the source values.
    """
    if value is None:
        return ('null',)
    if type(value) is bool:
        return ('boolean', value)
    if type(value) in (int, float):
        if type(value) is float and not math.isfinite(value):
            raise CatalogError('metadata must contain finite JSON values')
        return ('number', value)
    if type(value) is str:
        return ('string', value)
    if type(value) is list:
        return ('array', tuple(json_identity(item) for item in value))
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise CatalogError('metadata object keys must be strings')
        return ('object', tuple((key, json_identity(value[key])) for key in sorted(value)))
    raise CatalogError('metadata must contain finite JSON values')


def canonical_items(items):
    """Collapse identical repeated metadata; reject ambiguous IDs, never choose a winner."""
    result = {}
    identities = {}
    for item in items:
        if not isinstance(item, dict):
            raise CatalogError('manifest item must be an object')
        name = text(item.get('name'), 'item.name')
        kind = text(item.get('type'), 'item.type')
        if not NAME.fullmatch(name):
            raise CatalogError('invalid source item name')
        key = (kind, name)
        identity = json_identity(item)
        if key in identities and identities[key] != identity:
            raise CatalogError('conflicting duplicate item: ' + name)
        result[key] = item
        identities[key] = identity
    return [result[k] for k in sorted(result)]


def record_from(source, revision, item, kind, manifest_path, file_prefix='', description_origin='upstream'):
    base = raw_base(source, revision)
    name = text(item.get('name'), 'item.name')
    title = text(item.get('title'), 'item.title')
    description = text(item.get('description'), 'item.description')
    files = item.get('files')
    if not isinstance(files, list) or not files:
        raise CatalogError('item.files must be nonempty: ' + name)
    paths = [relative_file(f.get('path')) if isinstance(f, dict) else relative_file(None) for f in files]
    tags = strings(item.get('tags', item.get('categories', [])), 'item.tags')
    dependencies = []
    for key in ('dependencies', 'registryDependencies', 'devDependencies'):
        dependencies.extend(strings(item.get(key, []), 'item.' + key))
    previews = item.get('preview', {})
    if not isinstance(previews, dict):
        raise CatalogError('item.preview must be an object')
    preview_urls = [url(previews[key]) for key in ('poster', 'video') if key in previews]
    metadata = {key: item[key] for key in ('duration', 'dimensions', 'minCliVersion', 'deprecated', 'variables') if key in item}
    compatibility = {'css': 'css-live', 'react': 'port-react'}.get(kind, 'adapt-live')
    return {'id': '%s:%s:%s' % (source['id'], kind, name), 'source_id': source['id'], 'name': name,
            'kind': kind, 'title': title, 'description': description, 'description_origin': description_origin,
            'tags': sorted(set(tags)), 'metadata_url': base + manifest_path,
            'source_url': 'https://github.com/%s/tree/%s/%s' % (source['repository'], revision, file_prefix.rstrip('/') or 'source'),
            'download_urls': [base + file_prefix + urllib.parse.quote(path, safe='/') for path in paths],
            'preview_urls': sorted(set(preview_urls)),
            'dependencies': sorted(set(dependencies)), 'compatibility': compatibility, 'metadata': metadata,
            'available': True, 'usage': [], 'notes': [], 'localization': {}, 'visual_links': []}


def refresh_hyperframes(source, revision, fetch=fetch_text):
    base = raw_base(source, revision)
    summaries = canonical_items(items_of(fetch_json(base + source['manifest'], fetch)))
    index = fetch_json(base + 'docs/public/catalog-index.json', fetch)
    if not isinstance(index, list):
        raise CatalogError('HyperFrames preview index must be an array')
    previews = {}
    identities = {}
    for entry in index:
        object_value(entry, 'HyperFrames preview index entry')
        kind = text(entry.get('type'), 'preview index.type')
        name = text(entry.get('name'), 'preview index.name')
        if 'preview' in entry:
            url(entry['preview'])
        if 'href' in entry:
            href = text(entry['href'], 'preview index.href')
            if not href.startswith('/catalog/') or '..' in href or '\\' in href:
                raise CatalogError('invalid catalog page path')
        key = (kind, name)
        identity = json_identity(entry)
        if key in identities and identities[key] != identity:
            raise CatalogError('conflicting duplicate preview index item: %s:%s' % key)
        previews[key] = entry
        identities[key] = identity
    def one(summary):
        kind = summary['type'].removeprefix('hyperframes:')
        if kind not in {'block', 'component', 'example'}:
            raise CatalogError('unsupported HyperFrames item type')
        prefix = 'registry/%ss/%s/' % (kind, summary['name'])
        manifest_path = prefix + 'registry-item.json'
        item = fetch_json(base + manifest_path, fetch)
        if not isinstance(item, dict) or item.get('name') != summary['name'] or item.get('type') != summary['type']:
            raise CatalogError('item manifest disagrees with registry summary')
        record = record_from(source, revision, item, kind, manifest_path, prefix)
        preview = previews.get((kind, summary['name']), {})
        if 'preview' in preview:
            record['preview_urls'] = sorted(set(record['preview_urls'] + [url(preview['preview'])]))
        if 'href' in preview:
            record['catalog_url'] = url('https://hyperframes.heygen.com' + preview['href'])
        return record
    # Bounded concurrency avoids sequential registry metadata calls; never reads HTML/assets.
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    try:
        return [r for r in executor.map(one, summaries) if qualify_video(r)]
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


def refresh_motion(source, revision, fetch=fetch_text):
    manifest = fetch_json(raw_base(source, revision) + source['manifest'], fetch)
    tree = fetch_json('https://api.github.com/repos/%s/git/trees/%s?recursive=1' % (source['repository'], revision), fetch)
    if not isinstance(tree, dict) or ('truncated' in tree and not isinstance(tree['truncated'], bool)) or tree.get('truncated') or not isinstance(tree.get('tree'), list):
        raise CatalogError('Motion Primitives documentation tree is incomplete')
    docs = set()
    for entry in tree['tree']:
        object_value(entry, 'Motion Primitives documentation tree entry')
        docs.add(relative_file(entry.get('path')))
    records = []
    for item in canonical_items(items_of(manifest)):
        if item['type'] not in {'registry:ui', 'registry:hook'}:
            raise CatalogError('unsupported Motion Primitives item type')
        record = record_from(source, revision, item, 'react', source['manifest'])
        record['source_url'] = 'https://github.com/%s/blob/%s/%s' % (source['repository'], revision, item['files'][0]['path'])
        if 'app/docs/%s/page.mdx' % item['name'] in docs:
            record['catalog_url'] = 'https://motion-primitives.com/docs/' + item['name']
        records.append(record)
    return [r for r in records if qualify_video(r)]


def refresh_animate(source, revision, fetch=fetch_text):
    manifest = fetch(raw_base(source, revision) + source['manifest'])
    imports = re.findall(r"@import\s+['\"]([^'\"]+)['\"]\s*;", manifest)
    if not imports:
        raise CatalogError('Animate.css index contains no imports')
    records = []
    seen = set()
    for path in imports:
        relative_file(path)
        if path.startswith('_'):
            continue  # utility imports are not animation entries
        if not re.fullmatch(r'[a-z_]+/[A-Za-z0-9]+\.css', path):
            raise CatalogError('unknown Animate.css import: ' + path)
        if path in seen:
            continue
        seen.add(path)
        category, filename = path.split('/')
        name = filename[:-4]
        phrase = re.sub(r'([a-z])([A-Z])', r'\1 \2', name).lower()
        item = {'name': name, 'title': phrase.title(), 'description': '%s animation: %s. Animate one page element with CSS keyframes.' % (category.replace('_', ' '), phrase),
                'tags': [category.replace('_', '-')] + phrase.split(), 'files': [{'path': path}]}
        record = record_from(source, revision, item, 'css', source['manifest'], 'source/', 'derived-from-import-name')
        record['source_url'] = 'https://github.com/%s/blob/%s/source/%s' % (source['repository'], revision, path)
        record['catalog_url'] = 'https://animate.style/'
        record['metadata']['demo_instruction'] = 'Use See animations, then select ' + name + ' in the animation picker.'
        records.append(record)
    if not records:
        raise CatalogError('Animate.css index contains no animations')
    return [r for r in records if qualify_video(r)]


def qualify_video(record):
    """Conservative metadata qualification; no runtime LLM or automatic installation."""
    if record['source_id'] == 'motion-primitives':
        choice = MOTION_VIDEO.get(record['name'])
        if choice is None:
            return False  # interactive UI/static utilities are outside this video catalog
        role, reason = choice
    elif record['source_id'] == 'animate-css':
        tags = record['tags']
        role = 'opening' if any('entrance' in t for t in tags) else 'transition' if any('exit' in t for t in tags) else 'highlight'
        reason = 'CSS element motion for a video %s; scope it to an owned page element.' % role
    else:
        tags = set(record['tags'])
        known_caption = record['name'] in {'caption-pill-karaoke', 'caption-editorial-emphasis', 'caption-neon-glow', 'caption-parallax-layers'}
        if not known_caption and not MOTION_WORDS.search(record['description']):
            return False  # do not infer animation from a static frame/layout/utility name
        if any(t in tags for t in ('caption', 'captions', 'caption-style')):
            role = 'caption'
        elif any(t in tags for t in ('transition', 'transitions')):
            role = 'transition'
        elif any(t in tags for t in ('background', 'ambient')):
            role = 'background'
        elif any(t in tags for t in ('data', 'chart', 'stats')):
            role = 'data'
        elif any(t in tags for t in ('highlight', 'marker')):
            role = 'highlight'
        elif any(t in tags for t in ('callout', 'hand-drawn')):
            role = 'callout'
        elif any(t in tags for t in ('title', 'headline', 'typography', 'text')):
            role = 'title'
        elif any(t in tags for t in ('overlay', 'overlays')):
            role = 'overlay'
        else:
            role = 'scene'
        reason = 'Native HyperFrames %s motion described by upstream metadata; adapt to live page ownership.' % role
    record['video_roles'] = [role]
    record['video_reason'] = reason
    return True


ADAPTERS = {'hyperframes': refresh_hyperframes, 'animate-css': refresh_animate, 'motion-primitives': refresh_motion}


def refresh(data, selected, fetch=fetch_text):
    validate(data)
    fresh = copy.deepcopy(data)
    by_id = {r['id']: r for r in data['records']}
    selected_ids = set(selected)
    available_ids = {s['id'] for s in data['sources']}
    if not selected_ids or not selected_ids <= available_ids:
        raise CatalogError('unknown or empty source selection')
    retained = [r for r in fresh['records'] if r['source_id'] not in selected_ids]
    for source in fresh['sources']:
        if source['id'] not in selected_ids:
            continue
        commit = fetch_json('https://api.github.com/repos/%s/commits/main' % source['repository'], fetch)
        revision = commit.get('sha') if isinstance(commit, dict) else None
        if not isinstance(revision, str) or not SHA.fullmatch(revision):
            raise CatalogError('commit response missing SHA')
        license_text = fetch(raw_base(source, revision) + source['license_path'])
        if source['license']['check'] not in license_text:
            raise CatalogError('source license changed; review it before refresh')
        records = ADAPTERS[source['adapter']](source, revision, fetch)
        new_ids = {r['id'] for r in records}
        for record in records:
            old = by_id.get(record['id'])
            if old:
                record['usage'] = copy.deepcopy(old['usage'])
                record['notes'] = copy.deepcopy(old['notes'])
                presentation = usable_record(old, revision)
                record['localization'] = {lang: value for lang, value in presentation['localization'].items() if value['source_hash'] == content_hash(record)}
                record['visual_links'] = [link for link in presentation.get('visual_links', []) if link['target_fingerprint'] == visual_fingerprint(record)]
        # Preserve authored annotations even when upstream removes their animation.
        for old in by_id.values():
            if old['source_id'] == source['id'] and old['id'] not in new_ids and (old['usage'] or old['notes']):
                retired = copy.deepcopy(old); retired['available'] = False; records.append(retired)
        retained.extend(records)
        fresh['revisions'][source['id']] = revision
    fresh['records'] = sorted(retained, key=lambda r: r['id'])
    return validate(fresh)


def atomic_write(path, data):
    path = Path(path)
    payload = json.dumps(validate(data), ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(payload)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def terms(value):
    normalized = unicodedata.normalize('NFD', value).encode('ascii', 'ignore').decode('ascii')
    return re.findall(r'[a-z0-9]+', normalized.lower())


def search(data, query='', source=None, kind=None, tag=None, used='any', license_access=None, compatibility=None, limit=5, role=None):
    validate(data)
    if not isinstance(query, str) or len(query) > 500 or (query.strip() and not terms(query)):
        raise CatalogError('query must contain Latin words/numbers and be at most 500 characters')
    sources = {s['id']: s for s in data['sources']}
    choices = [(source, set(sources), 'source'), (kind, KINDS, 'kind'), (used, {'any', 'yes', 'no'}, 'used'),
               (license_access, {'permissive', 'conditional'}, 'license access'), (compatibility, COMPATIBILITY, 'compatibility'), (role, VIDEO_ROLES, 'video role')]
    for value, allowed, label in choices:
        if value is not None and value not in allowed:
            raise CatalogError('unknown %s filter: %s' % (label, value))
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise CatalogError('limit must be between 1 and 50')
    if tag is not None and (not isinstance(tag, str) or not tag.strip()):
        raise CatalogError('tag must be nonempty')
    needle = set(terms(query))
    matches = []
    for record in data['records']:
        s = sources[record['source_id']]
        if not record['available']:
            continue
        if source is not None and record['source_id'] != source:
            continue
        if kind is not None and record['kind'] != kind:
            continue
        if tag is not None and tag not in record['tags']:
            continue
        if used != 'any' and bool(record['usage']) != (used == 'yes'):
            continue
        if license_access is not None and s['license']['access'] != license_access:
            continue
        if compatibility is not None and record['compatibility'] != compatibility:
            continue
        if role is not None and role not in record['video_roles']:
            continue
        fields = [(record['name'], 8), (record['title'], 5), (' '.join(record['tags']), 3),
                  (record['description'], 1), (' '.join(record['notes']), 1), (record['video_reason'], 1),
                  (' '.join(v['description'] for v in usable_record(record, data['revisions'][record['source_id']])['localization'].values()), 1)]
        score = sum(weight * len(needle & set(terms(value))) for value, weight in fields)
        if needle and score == 0:
            continue
        result = usable_record(record, data['revisions'][record['source_id']])
        result.update(score=score, matched_terms=sorted(needle & set(terms(' '.join(v for v, _ in fields)))),
                      source={'id': s['id'], 'name': s['name'], 'scope': s['scope'], 'compatibility_note': s['compatibility_note'],
                              'revision': data['revisions'][s['id']]}, license={**s['license'], 'url': raw_base(s, data['revisions'][s['id']]) + s['license_path']})
        matches.append(result)
    matches.sort(key=lambda r: (-r['score'], r['id']))
    return {'schema_version': 1, 'command': 'search', 'ranking': 'latin-words-v1', 'query': query,
            'filters': {'source': source, 'kind': kind, 'tag': tag, 'used': used, 'license_access': license_access, 'compatibility': compatibility, 'role': role},
            'total': len(matches), 'limit': limit, 'truncated': len(matches) > limit, 'results': matches[:limit]}


def check_usage(data, repo_root):
    """Check recorded file/function references without executing page code."""
    validate(data)
    root = Path(repo_root).resolve()
    checked = 0
    missing = []
    for record in data['records']:
        for use in record['usage']:
            checked += 1
            path = (root / use['file']).resolve()
            if root not in path.parents:
                raise CatalogError('usage path escapes repository: ' + use['file'])
            try:
                source = path.read_text(encoding='utf-8')
            except OSError:
                source = ''
            pattern = r'(?:const|let|function)\s+' + re.escape(use['function']) + r'\s*(?:=|\()'
            if not re.search(pattern, source):
                missing.append({'id': record['id'], 'file': use['file'], 'function': use['function']})
    if missing:
        raise CatalogError('missing usage references: ' + json.dumps(missing))
    return {'schema_version': 1, 'command': 'check-usage', 'valid': True, 'checked': checked}


def write_html(data, out, source_id=None):
    """Generate a self-contained offline viewer; external links need explicit clicks."""
    validate(data)
    sources = {s['id']: s for s in data['sources']}
    if source_id is not None and source_id not in sources:
        raise CatalogError('unknown source filter: ' + source_id)
    records = [usable_record(r, data['revisions'][r['source_id']]) for r in data['records'] if r['available'] and (source_id is None or r['source_id'] == source_id)]
    payload = {'records': records, 'sources': list(sources.values()), 'revisions': data['revisions']}
    # HTML script raw-text parsing does not respect JSON quotes: escape '<' to
    # prevent source metadata from terminating the data block with </script>.
    embedded = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    script = Path(__file__).with_name('catalog-ui.js').read_text(encoding='utf-8')
    style = Path(__file__).with_name('catalog-ui.css').read_text(encoding='utf-8')
    page = '''<!doctype html><html lang="hu"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'unsafe-inline' https:; connect-src https://hyperframes.heygen.com; img-src https: data:; frame-src https: about:; media-src https: blob:; font-src https: data:"><title>Animációkatalógus</title><style>%s</style></head><body><div id="app"></div><noscript>A katalógusnézőhöz JavaScript szükséges. / JavaScript is required for the catalog viewer.</noscript><script id="catalog-data" type="application/json">%s</script><script>%s</script></body></html>''' % (style, embedded, script)
    out = Path(out).resolve()
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding='utf-8')
    except OSError as error:
        raise CatalogError('cannot write HTML: ' + str(error)) from error
    return {'schema_version': 1, 'command': 'html', 'path': str(out), 'records': len(records), 'categories': len(set(role for r in records for role in r['video_roles']))}


def import_translations(data, translations):
    """Import complete authored HU source descriptions bound to exact current text."""
    updated = copy.deepcopy(validate(data))
    if not isinstance(translations, dict) or type(translations.get('schema_version')) is not int or translations.get('schema_version') != 1 or not isinstance(translations.get('translations'), list):
        raise CatalogError('expected version-1 translations array')
    by_id = {record['id']: record for record in updated['records']}
    seen = set()
    for row in translations['translations']:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or row['id'] not in by_id or row['id'] in seen:
            raise CatalogError('unknown or duplicate translation ID')
        record = by_id[row['id']]
        if row.get('source_hash') != content_hash(record):
            raise CatalogError('translation source text changed: ' + row['id'])
        text(row.get('description'), 'Hungarian source description')
        record['localization'] = {'hu': {'description': row['description'], 'source_hash': row['source_hash']},
                                  'en': {'description': record['description'], 'source_hash': row['source_hash']}}
        seen.add(row['id'])
    if not seen:
        raise CatalogError('empty translation import')
    return validate(updated), len(seen)


def mark_used(data, record_id, filename, function, relationship, detail, repo_root):
    """After actual integration, upsert one validated file/function usage reference."""
    updated = copy.deepcopy(validate(data))
    record = next((r for r in updated['records'] if r['id'] == record_id), None)
    if record is None:
        raise CatalogError('unknown record ID: ' + record_id)
    use = {'file': filename, 'function': function, 'relationship': relationship, 'detail': detail}
    record['usage'] = [u for u in record['usage'] if (u['file'], u['function']) != (filename, function)] + [use]
    record['usage'].sort(key=lambda u: (u['file'], u['function']))
    validate(updated)
    # Check the newly marked reference without blocking unrelated authored records.
    check_data = copy.deepcopy(updated)
    for other in check_data['records']:
        other['usage'] = [use] if other['id'] == record_id else []
    check_usage(check_data, repo_root)
    return updated


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise CatalogError(message)


def main(argv=None):
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--catalog', type=Path, default=DEFAULT_CATALOG)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('search'); p.add_argument('--query', default=''); p.add_argument('--source'); p.add_argument('--kind'); p.add_argument('--tag')
    p.add_argument('--used', default='any'); p.add_argument('--license-access'); p.add_argument('--compatibility'); p.add_argument('--limit', type=int, default=5); p.add_argument('--role')
    p = sub.add_parser('show'); p.add_argument('id')
    p = sub.add_parser('import-translations'); p.add_argument('--file', type=Path, required=True)
    p = sub.add_parser('mark-used'); p.add_argument('id'); p.add_argument('--file', required=True); p.add_argument('--function', required=True); p.add_argument('--relationship', required=True); p.add_argument('--detail', required=True); p.add_argument('--root', type=Path, default=ROOT.parents[1])
    sub.add_parser('sources'); sub.add_parser('validate')
    p = sub.add_parser('html'); p.add_argument('--out', type=Path, required=True); p.add_argument('--source')
    p = sub.add_parser('check-usage'); p.add_argument('--root', type=Path, default=ROOT.parents[1])
    p = sub.add_parser('refresh'); p.add_argument('--source', action='append')
    try:
        args = parser.parse_args(argv)
        data = validate(read_json(args.catalog))
        if args.command == 'search':
            result = search(data, args.query, args.source, args.kind, args.tag, args.used, args.license_access, args.compatibility, args.limit, args.role)
        elif args.command == 'import-translations':
            updated, count = import_translations(data, read_json(args.file))
            atomic_write(args.catalog, updated)
            result = {'schema_version': 1, 'command': 'import-translations', 'imported': count}
        elif args.command == 'mark-used':
            updated = mark_used(data, args.id, args.file, args.function, args.relationship, args.detail, args.root)
            atomic_write(args.catalog, updated)
            result = {'schema_version': 1, 'command': 'mark-used', 'id': args.id, 'usage': next(r['usage'] for r in updated['records'] if r['id'] == args.id)}
        elif args.command == 'show':
            records = [r for r in data['records'] if r['id'] == args.id]
            if not records:
                raise CatalogError('unknown record ID: ' + args.id)
            r = records[0]; source = next(s for s in data['sources'] if s['id'] == r['source_id'])
            result = {'schema_version': 1, 'command': 'show', 'record': usable_record(r, data['revisions'][r['source_id']]), 'source': source, 'revision': data['revisions'][source['id']],
                      'license': {**source['license'], 'url': raw_base(source, data['revisions'][source['id']]) + source['license_path']}}
        elif args.command == 'sources':
            result = {'schema_version': 1, 'command': 'sources', 'sources': data['sources'], 'revisions': data['revisions']}
        elif args.command == 'html':
            result = write_html(data, args.out, args.source)
        elif args.command == 'check-usage':
            result = check_usage(data, args.root)
        elif args.command == 'validate':
            result = {'schema_version': 1, 'command': 'validate', 'valid': True, 'records': len(data['records'])}
        else:
            updated = refresh(data, args.source or [s['id'] for s in data['sources']])
            atomic_write(args.catalog, updated)
            result = {'schema_version': 1, 'command': 'refresh', 'records': len(updated['records']), 'revisions': updated['revisions'],
                      'counts': {s['id']: sum(r['source_id'] == s['id'] and r['available'] for r in updated['records']) for s in updated['sources']}}
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 0
    except (CatalogError, SourceError) as error:
        print(json.dumps({'schema_version': 1, 'error': str(error)[:1000], 'error_type': type(error).__name__}))
        return 3 if isinstance(error, SourceError) else 2


if __name__ == '__main__':
    sys.exit(main())
