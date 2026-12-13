#!/usr/bin/env python3
"""Keep one term per concept, and prove where it is used.

The glossary is a TSV with one row per concept:

  concept_id  en  ar  scope  status  note

  concept_id  stable id, e.g. "core", "tier", "glyph"
  en          the English term as it appears in the source text
  ar          the Arabic term that must be used for it
  scope       optional key prefix the rule applies to ("" = everywhere)
  status      approved | draft | banned
  note        why, or which alternative was rejected

What it checks:
  1. adherence   every source string containing `en` inside `scope` has a target that uses `ar`
  2. collision   two different concepts carrying the same Arabic term
  3. unused      a concept that no source string uses (stale row)
  4. drift       the same English term mapped to more than one Arabic term

Usage:
  check_glossary.py GLOSSARY.tsv SOURCE TARGET [--json] [--report FILE]
Exit 0 = no violations, 1 = violations, 2 = usage error.
"""
import argparse, json, re, sys, collections
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from check_placeholders import load as load_messages


def read_glossary(path):
    rows = []
    for i, line in enumerate(open(path, encoding='utf-8')):
        line = line.rstrip('\n')
        if not line.strip() or line.startswith('#'):
            continue
        f = line.split('\t')
        if i == 0 and f[0].lower() == 'concept_id':
            continue
        while len(f) < 6:
            f.append('')
        rows.append(dict(concept_id=f[0], en=f[1], ar=f[2], scope=f[3],
                         status=(f[4] or 'approved').strip(), note=f[5]))
    return rows


def uses(text, term):
    return re.search(r'(?<![A-Za-z])' + re.escape(term) + r'(?![A-Za-z])', text, re.I) is not None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('glossary'); ap.add_argument('source'); ap.add_argument('target')
    ap.add_argument('--json', action='store_true'); ap.add_argument('--report')
    a = ap.parse_args()
    rows = read_glossary(a.glossary)
    src = load_messages(a.source); tgt = load_messages(a.target)

    def src_text(e): return e['plural'] or e['id']
    def tgt_text(e): return e['str']

    violations, unused, usage = [], [], collections.Counter()
    for r in rows:
        if r['status'] != 'approved' or not r['en']:
            continue
        hits = 0
        for k, e in src.items():
            if r['scope'] and not k.startswith(r['scope']):
                continue
            if not uses(src_text(e), r['en']):
                continue
            hits += 1
            usage[r['concept_id']] += 1
            tv = tgt_text(tgt[k]) if k in tgt else ''
            if r['ar'] and r['ar'] not in tv:
                violations.append({'concept': r['concept_id'], 'key': k, 'expected': r['ar'],
                                   'source_text': src_text(e)[:120], 'target_text': tv[:120]})
        if hits == 0:
            unused.append(r['concept_id'])

    by_ar = collections.defaultdict(set)
    for r in rows:
        if r['ar'] and r['status'] == 'approved':
            by_ar[r['ar']].add(r['concept_id'])
    collisions = [{'ar': ar, 'concepts': sorted(ids)} for ar, ids in by_ar.items() if len(ids) > 1]

    by_en = collections.defaultdict(set)
    for r in rows:
        if r['en'] and r['status'] == 'approved':
            by_en[r['en'].lower()].add(r['ar'])
    drift = [{'en': en, 'terms': sorted(t)} for en, t in by_en.items() if len(t) > 1]

    report = {'concepts': len(rows), 'violations': violations, 'collisions': collisions,
              'unused': unused, 'drift': drift, 'usage': dict(usage),
              'clean': not (violations or collisions or drift)}
    if a.report:
        json.dump(report, open(a.report, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print('concepts: %d' % len(rows))
        print('adherence violations: %d' % len(violations))
        for v in violations[:15]:
            print('  %s [%s] expected %r in: %s' % (v['concept'], v['key'], v['expected'], v['target_text'][:60]))
        print('same Arabic term for two concepts: %d' % len(collisions))
        for c in collisions: print('  %r -> %s' % (c['ar'], c['concepts']))
        print('one English term, two Arabic terms: %d' % len(drift))
        for d in drift: print('  %r -> %s' % (d['en'], d['terms']))
        print('unused concepts: %s' % (', '.join(unused) or 'none'))
        print('RESULT:', 'CLEAN' if report['clean'] else 'PROBLEMS')
    return 0 if report['clean'] else 1


if __name__ == '__main__':
    sys.exit(main())
