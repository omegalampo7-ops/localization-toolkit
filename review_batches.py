#!/usr/bin/env python3
"""Split a translation into review batches and prove every line was reviewed.

A batch is the unit of human review: a fixed number of keys, each with its source text and its
current translation, laid out in a TSV you edit or check off. The state file records which
batches are closed, so coverage is a fact and not a memory.

Commands:
  init    SOURCE TARGET --out DIR [--size 60]     create batches/ and state.json
  status  --out DIR [--verify]                    progress; --verify exits 1 on any gap
  close   --out DIR --batch 3 [--note "..."]      mark one batch reviewed

Coverage rule: every source key lands in exactly one batch, and no batch may be closed twice.
`status --verify` fails if a key is in no batch, a key is in two batches, or a batch is open.
"""
import argparse, json, os, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from check_placeholders import load as load_messages


def cmd_init(a):
    src = load_messages(a.source); tgt = load_messages(a.target)
    os.makedirs(os.path.join(a.out, 'batches'), exist_ok=True)
    keys = list(src)
    state = {'source': os.path.abspath(a.source), 'target': os.path.abspath(a.target),
             'size': a.size, 'batches': []}
    for i in range(0, len(keys), a.size):
        chunk = keys[i:i + a.size]
        n = len(state['batches']) + 1
        path = os.path.join(a.out, 'batches', 'batch-%03d.tsv' % n)
        with open(path, 'w', encoding='utf-8') as f:
            f.write('key\tsource\ttarget\treviewed\tnote\n')
            for k in chunk:
                s = src[k]['plural'] or src[k]['id']
                t = tgt[k]['str'] if k in tgt else ''
                f.write('%s\t%s\t%s\t\t\n' % (k, s.replace('\t', ' '), t.replace('\t', ' ')))
        state['batches'].append({'n': n, 'file': os.path.relpath(path, a.out),
                                 'keys': len(chunk), 'closed': False, 'note': ''})
    json.dump(state, open(os.path.join(a.out, 'state.json'), 'w', encoding='utf-8'), indent=1)
    print('batches: %d | keys: %d | size: %d' % (len(state['batches']), len(keys), a.size))


def load_state(out):
    return json.load(open(os.path.join(out, 'state.json'), encoding='utf-8'))


def cmd_status(a):
    st = load_state(a.out)
    total = sum(b['keys'] for b in st['batches'])
    closed = sum(b['keys'] for b in st['batches'] if b['closed'])
    openb = [b['n'] for b in st['batches'] if not b['closed']]
    print('batches %d | keys %d | reviewed %d (%.1f%%)' % (len(st['batches']), total, closed,
                                                          100.0 * closed / total if total else 0))
    print('open batches: %s' % (', '.join(map(str, openb)) if openb else 'none'))
    if a.verify:
        seen, dup = set(), []
        for b in st['batches']:
            path = os.path.join(a.out, b['file'])
            with open(path, encoding='utf-8') as f:
                next(f)
                for line in f:
                    k = line.split('\t', 1)[0]
                    if k in seen: dup.append(k)
                    seen.add(k)
        src = load_messages(st['source'])
        missing = [k for k in src if k not in seen]
        ok = not openb and not dup and not missing
        print('keys never assigned: %d' % len(missing))
        print('keys in two batches: %d' % len(dup))
        print('VERIFY:', 'COMPLETE' if ok else 'INCOMPLETE')
        return 0 if ok else 1
    return 0


def cmd_close(a):
    st = load_state(a.out)
    for b in st['batches']:
        if b['n'] == a.batch:
            if b['closed']:
                print('batch %d was already closed' % a.batch); return 2
            b['closed'] = True; b['note'] = a.note or b['note']
            json.dump(st, open(os.path.join(a.out, 'state.json'), 'w', encoding='utf-8'), indent=1)
            print('batch %d closed (%d keys)' % (b['n'], b['keys'])); return 0
    print('no such batch: %d' % a.batch); return 2


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    i = sub.add_parser('init'); i.add_argument('source'); i.add_argument('target')
    i.add_argument('--out', required=True); i.add_argument('--size', type=int, default=60)
    i.set_defaults(fn=cmd_init)
    s = sub.add_parser('status'); s.add_argument('--out', required=True)
    s.add_argument('--verify', action='store_true'); s.set_defaults(fn=cmd_status)
    c = sub.add_parser('close'); c.add_argument('--out', required=True)
    c.add_argument('--batch', type=int, required=True); c.add_argument('--note')
    c.set_defaults(fn=cmd_close)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
