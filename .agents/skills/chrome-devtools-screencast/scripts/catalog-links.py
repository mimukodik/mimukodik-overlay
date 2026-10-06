#!/usr/bin/env python3
"""Audit every saved human visual target; Python3.9+, stdlib, metadata only.

catalog-links.py [--import-report REPORT.json] [--catalog PATH] [--source ID] --out DETAILS.json [--apply]
JSON stdout is a bounded summary; full per-record evidence goes to --out.
--apply saves revision-bound visual_links to catalog atomically. HTTP status,
item title, demo markup and media bytes are checked separately. A correct title
without working-demo evidence remains unverified. Static images are posters,
never animation demos. No animation assets are installed or persisted.
Report input is validated even without --apply; malformed input cannot alter the
catalog or output report. Import is transactional and checks iframe URL/proof binding.
Exit 0 audited (invalid/unverified targets are findings), 2 invalid input/data.
"""
import copy
import concurrent.futures
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

spec = importlib.util.spec_from_file_location('catalog', Path(__file__).with_name('catalog.py'))
catalog = importlib.util.module_from_spec(spec); spec.loader.exec_module(catalog)
LIMIT = 2 * 1024 * 1024


class Document(HTMLParser):
    def __init__(self):
        super().__init__(); self.title = ''; self.in_title = False; self.tags = []; self.text = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}: self.skip += 1
        if tag == 'title': self.in_title = True
        if not self.skip: self.tags.append((tag, dict(attrs)))
    def handle_endtag(self, tag):
        if tag in {'script', 'style'}: self.skip = max(0, self.skip - 1)
        if tag == 'title': self.in_title = False
    def handle_data(self, value):
        if self.in_title: self.title += value
        if not self.skip: self.text.append(value)


def fingerprint(record):
    return hashlib.sha256(json.dumps([record.get('catalog_url'), record['preview_urls']], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def get_target(link):
    request = urllib.request.Request(link, headers={'User-Agent': 'Mozilla/5.0 (screencast-catalog-link-audit)', 'Accept': 'text/html,image/*,video/*'})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read(LIMIT + 1)
            return {'status': response.status, 'url': response.geturl(), 'content_type': response.headers.get('Content-Type', ''), 'body': body[:LIMIT], 'bounded': len(body)>LIMIT}
    except urllib.error.HTTPError as error:
        return {'status': error.code, 'url': error.geturl(), 'content_type': '', 'body': b'', 'bounded': False}
    except (OSError, urllib.error.URLError) as error:
        return {'status': 0, 'url': link, 'content_type': '', 'body': b'', 'bounded': False, 'error': str(error)[:1000]}


def assess(record, link, response):
    """Conservative semantic classification, shared by live audits and fixtures."""
    status=response['status']; mime=response['content_type'].split(';')[0]; body=response['body']
    kind = 'demo' if link == record.get('catalog_url') else 'image'
    state='unverified'; evidence='No matching live-demo evidence.'
    if status in {401,403,429}:
        state='restricted'; evidence='HTTP %s: automated access restricted; not verified.' % status
    elif status != 200:
        state='invalid' if status else 'unverified'; evidence='HTTP %s; target not validated.' % status
    elif mime.startswith('image/'):
        actual_image = body.startswith(b'\x89PNG\r\n\x1a\n') or body.startswith(b'\xff\xd8\xff') or body.startswith((b'GIF87a', b'GIF89a')) or (body.startswith(b'RIFF') and body[8:12]==b'WEBP')
        named = record['name'].lower() in link.lower()
        kind='image'; state='verified' if actual_image and named else 'unverified'; evidence='Image bytes and exact source-assigned item name in URL.' if state=='verified' else 'Image identity or bytes not established.'
    elif mime.startswith('video/'):
        kind='video'; actual_video=body[4:8]==b'ftyp' or body.startswith(b'\x1aE\xdf\xa3')
        state='verified' if actual_video and record['name'].lower() in link.lower() else 'unverified'; evidence='Video container and exact source-assigned item name in URL.' if state=='verified' else 'Video identity or container not established.'
    elif mime=='text/html':
        doc=Document(); doc.feed(body.decode('utf-8','replace'))
        text=' '.join(doc.text).lower(); title=doc.title.lower()
        matched=record['title'].lower() in title or record['name'].lower().replace('-',' ') in title
        if any(s in title for s in ['404','not found','access denied','sign in','just a moment']):
            state='invalid'; evidence='Soft error/login/challenge title: '+doc.title[:180]
        elif record['source_id']=='animate-css':
            picker=any(attrs.get('data-animation')==record['name'] for _,attrs in doc.tags)
            state='verified' if picker and 'see animations' in text else 'unverified'; kind='picker'; evidence='Official named animation picker entry and visible See animations control.' if state=='verified' else 'Named picker entry not present.'
        elif not matched:
            state='invalid'; evidence='Page title does not identify requested item: '+doc.title[:180]
        elif record['source_id']=='motion-primitives':
            preview=any(attrs.get('data-state')=='active' and attrs.get('role')=='tabpanel' for _,attrs in doc.tags)
            state='verified' if preview and 'examples' in text and 'preview' in text else 'unverified'; evidence='Exact item title and rendered active preview example panel.' if state=='verified' else 'Exact item title, but rendered interactive demo not established.'
        else:
            evidence='Exact item title; matching ready player and advancing playback require browser verification.'
    else:
        state='invalid'; evidence='Expected visual target, received '+(mime or 'unknown content type')
    return {'url': link, 'final_url':response['url'], 'kind':kind, 'status':state, 'http_status':status, 'evidence':evidence, 'target_fingerprint':fingerprint(record)}


def audit(data, source=None, fetch=get_target):
    catalog.validate(data)
    if source and source not in {s['id'] for s in data['sources']}: raise catalog.CatalogError('unknown source')
    records=[r for r in data['records'] if r['available'] and (not source or r['source_id']==source)]
    links=sorted({link for r in records for link in ([r['catalog_url']] if 'catalog_url' in r else [])+r['preview_urls']})
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        responses=dict(zip(links,pool.map(fetch,links)))
    results=[]
    for record in records:
        for link in ([record['catalog_url']] if 'catalog_url' in record else [])+record['preview_urls']:
            results.append({'id':record['id'], 'source_id':record['source_id'], 'revision':data['revisions'][record['source_id']], **assess(record,link,responses[link])})
    return {'schema_version':1,'records':len(records),'unique_targets':len(links),'results':results}


def apply_report(data, report, source=None):
    """Import only findings bound to this exact source revision and target set."""
    data = copy.deepcopy(catalog.validate(data))
    if not isinstance(report, dict) or type(report.get('schema_version')) is not int or report['schema_version'] != 1:
        raise catalog.CatalogError('audit report needs schema_version 1')
    for key in ('records', 'unique_targets'):
        if type(report.get(key)) is not int or report[key] < 0:
            raise catalog.CatalogError('audit report needs nonnegative ' + key)
    if source is not None and (not isinstance(source, str) or source not in {s['id'] for s in data['sources']}):
        raise catalog.CatalogError('unknown source')
    rows = report.get('results') if isinstance(report, dict) else None
    if not isinstance(rows, list): raise catalog.CatalogError('audit report needs results')
    by_id = {record['id']: record for record in data['records']}
    grouped = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or row['id'] not in by_id: raise catalog.CatalogError('unknown audit record')
        record = by_id[row['id']]
        expected = ([record['catalog_url']] if 'catalog_url' in record else []) + record['preview_urls']
        if row.get('source_id') != record['source_id'] or row.get('revision') != data['revisions'][record['source_id']] or row.get('target_fingerprint') != fingerprint(record) or row.get('url') not in expected:
            raise catalog.CatalogError('audit does not match current source/targets')
        if source and source != record['source_id']: raise catalog.CatalogError('audit contains another source')
        group = grouped.setdefault(record['id'], [])
        if any(old['url'] == row['url'] for old in group): raise catalog.CatalogError('duplicate audit target')
        group.append({key: value for key, value in row.items() if key not in {'id', 'source_id'}})
    for record_id, findings in grouped.items(): by_id[record_id]['visual_links'] = findings
    return catalog.validate(data)


def main(argv=None):
    parser=catalog.JsonArgumentParser(description=__doc__)
    parser.add_argument('--catalog',type=Path,default=catalog.DEFAULT_CATALOG);parser.add_argument('--source');parser.add_argument('--out',type=Path,required=True);parser.add_argument('--apply',action='store_true');parser.add_argument('--import-report',type=Path)
    try:
        args=parser.parse_args(argv);data=catalog.read_json(args.catalog);report=catalog.read_json(args.import_report) if args.import_report else audit(data,args.source)
        updated = apply_report(data, report, args.source)
        args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        if args.apply:
            catalog.atomic_write(args.catalog, updated)
        counts={s:sum(r['status']==s for r in report['results']) for s in ['verified','invalid','unverified','restricted']}
        print(json.dumps({'schema_version':1,'command':'audit-links','records':report['records'],'unique_targets':report['unique_targets'],'counts':counts,'details':str(args.out.resolve()),'applied':args.apply}));return 0
    except (catalog.CatalogError,OSError) as error:
        print(json.dumps({'schema_version':1,'error':str(error)[:1000]}));return 2


if __name__=='__main__':sys.exit(main())
