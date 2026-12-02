#!/usr/bin/env python3
"""Verify this extracted research archive without network access."""
from pathlib import Path
import json, hashlib, csv, re, urllib.parse
root=Path(__file__).resolve().parent.parent

def check():
    manifest=json.loads((root/'MANIFEST.json').read_text(encoding='utf-8'))
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    for item in manifest['payload']:
        p=root/item['path'];assert p.is_file(),item['path'];assert p.stat().st_size==item['bytes'],item['path'];assert sha(p)==item['sha256'],item['path']
    entries={}
    for line in (root/'SHA256SUMS.txt').read_text().splitlines():
        digest,path=line.split('  ',1);assert path not in entries;entries[path]=digest;assert sha(root/path)==digest,path
    assert set(entries)=={x['path'] for x in manifest['payload']}|{'MANIFEST.json'}
    with (root/'15-Source-Registry'/'SOURCE-REGISTRY.csv').open(newline='',encoding='utf-8') as h: records=list(csv.DictReader(h))
    ids={x['source_id'] for x in records};assert len(ids)==len(records)==manifest['counts']['indexed_sources'];assert len({x['canonical_url'] for x in records})==len(records)
    assert all(x['retrieval_date'] and x['licence_redistribution'] and x['evidence_level'] for x in records)
    original=json.loads((root/'15-Source-Registry'/'ACQUIRED-ORIGINALS.json').read_text());assert len(original)==manifest['counts']['externally_acquired_files']
    for item in original:
        p=root/item['path'];b=p.read_bytes();assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==item['git_blob_sha'];assert sha(p)==item['sha256'];assert item['source_id'] in ids
    required=['README.md','MASTER-RESEARCH-INDEX.md','LITERATURE-REVIEW.md','ALGORITHM-TAXONOMY.md','PROJECT-SPECIFIC-FINDINGS.md','RESEARCH-GAPS.md','DATASET-CATALOGUE.md','OPEN-SOURCE-CATALOGUE.md','SOURCE-REGISTRY.csv','LICENCES.md','SEARCH-LOG.md','ACQUISITION-LOG.md','MANIFEST.json','SHA256SUMS.txt']
    assert all(any(root.rglob(name)) for name in required)
    sections=[p for p in root.iterdir() if p.is_dir() and re.match(r'^\d\d-',p.name)];assert len(sections)==16 and all(any(p.iterdir()) for p in sections)
    links=0
    for entry in manifest['payload']:
        p=root/entry['path']
        if p.suffix!='.md':continue
        for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
            if target.startswith(('https://','http://','#','mailto:')):continue
            path=urllib.parse.unquote(target.split('#')[0]);q=(p.parent/path).resolve();assert q.is_relative_to(root),f'link outside root: {target}';assert q.exists(),f'{p.name}: {target}';links+=1
    print(json.dumps({'result':'PASS','payload_files':len(manifest['payload']),'sha256_entries_verified':len(entries),'source_registry_rows':len(records),'exact_git_blobs_verified':len(original),'sections':len(sections),'internal_markdown_links_verified':links,'required_files':len(required)},indent=2))
if __name__=='__main__':check()
