#!/usr/bin/env python3
"""Checks every candidate profile in profiles against the editorial format."""
import glob, json, re, sys
CATS = ['economy','democracy','healthcare','immigration','foreign-policy','education',
        'public-safety','energy-climate','reproductive-rights','ai-technology']
KINDS = ['position','policy','votes','statements']
errors = []
for path in sorted(glob.glob('profiles/*.json')):
    if path.endswith('_template.json'): continue
    try: d = json.load(open(path))
    except Exception as e: errors.append(f'{path}: not valid JSON ({e})'); continue
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', d.get('reviewed','')): errors.append(f'{path}: "reviewed" must be YYYY-MM-DD')
    for cat, body in d.get('categories', {}).items():
        if cat not in CATS: errors.append(f'{path}: unknown category "{cat}"'); continue
        if len(body.get('summary','').split()) > 40: errors.append(f'{path}: {cat} summary is over 40 words')
        for kind in KINDS:
            for i, e in enumerate(body.get(kind, [])):
                where = f'{path}: {cat}.{kind}[{i}]'
                if not e.get('text'): errors.append(f'{where}: missing text')
                if not re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?', e.get('date','')): errors.append(f'{where}: date must be YYYY, YYYY-MM or YYYY-MM-DD')
                s = e.get('source') or {}
                if not s.get('title') or not s.get('publisher'): errors.append(f'{where}: source needs title and publisher')
                if not str(s.get('url','')).startswith('https://'): errors.append(f'{where}: source url must start with https://')
print('\n'.join(errors) if errors else 'All profiles OK')
sys.exit(1 if errors else 0)
