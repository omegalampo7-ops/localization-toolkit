#!/usr/bin/env python3
"""Compare the placeholders of every key between a source file and its translation.

It answers one question per key: does the translation carry exactly the placeholders the
source carries, same kind and same count. A key that lost one shows a number missing; a key
that gained one crashes the game at format time.

Formats: .po (gettext), .properties (key = value), .json (flat or nested; nested keys become
a.b.c). Detection is by file suffix, or force it with --format.

Usage:
  check_placeholders.py SOURCE TARGET [--format po|properties|json] [--json] [--report FILE]
Exit code 0 = clean, 1 = problems, 2 = usage/parse error.
"""
import argparse, json, re, sys

# A '%' that follows a letter or digit is a literal percent sign in prose ("50% off"),
# not a format spec, so it is not matched. The space flag is not allowed for the same reason.
PRINTF = re.compile(r'(?<![0-9A-Za-z%])%(?:(\d+)\$)?[-#+0,(]*\d*(?:\.\d+)?([bBhHsScCdoxXeEfgGaA%])')
BRACE = re.compile(r'\{([A-Za-z0-9_.]+)\}')
DOLLAR_BRACE = re.compile(r'\$\{([A-Za-z0-9_.]+)\}')
BRACE_MODE = 'icu'  # icu: {name} is a placeholder. dollar: only ${name}. none: braces ignored.


def placeholders(text):
    """Multiset of placeholders in one message, as sorted list of tokens."""
    out = []
    # a literal hex colour such as %ff0000 is not a format spec
    text = re.sub(r'%(?=[0-9a-fA-F]{6}(?![0-9a-fA-F]))', '\x00HEX\x00', text)
    for idx, conv in PRINTF.findall(text):
        if conv == '%':
            continue  # a literal percent sign, not a value placeholder
        out.append('%' + (idx + '$' if idx else '') + conv.lower())
    if BRACE_MODE == 'dollar':
        for name in DOLLAR_BRACE.findall(text):
            out.append('${' + name + '}')
    elif BRACE_MODE == 'icu':
        for name in BRACE.findall(text):
            out.append('{' + name + '}')
    return sorted(out)


# ---------- parsers: each returns {key: message} ----------

def parse_properties(path):
    d = {}
    for raw in open(path, encoding='utf-8-sig'):
        line = raw.rstrip('\n').rstrip('\r')
        if not line.strip() or line.lstrip()[:1] in ('#', '!'):
            continue
        if '=' in line:
            k, v = line.split('=', 1)
        elif ':' in line:
            k, v = line.split(':', 1)
        else:
            continue
        d[k.strip()] = {'id': v.strip(), 'plural': None, 'str': v.strip(), 'strs': [v.strip()]}
    return d


def parse_po(path):
    d = {}
    key, val, mode, plural, forms = None, None, None, None, []
    def flush():
        nonlocal key, val, mode, plural, forms
        if key:
            strs = [''.join(f) for f in forms] if forms else [''.join(val or [])]
            d[''.join(key)] = {'id': ''.join(key), 'plural': ''.join(plural) if plural else None,
                               'str': '\n'.join(strs), 'strs': strs}
        key, val, mode, plural, forms = None, None, None, None, []
    for raw in open(path, encoding='utf-8'):
        line = raw.rstrip('\n')
        if not line.strip() or line.startswith('#'):
            continue
        m = re.match(r'msgid "(.*)"$', line)
        if m:
            flush(); key = [m.group(1)]; val = []; mode = 'id'; continue
        m = re.match(r'msgid_plural "(.*)"$', line)
        if m:
            plural = [m.group(1)]; mode = 'idp'; continue
        m = re.match(r'msgstr\[(\d+)\] "(.*)"$', line)
        if m:
            i = int(m.group(1))
            while len(forms) <= i: forms.append([])
            forms[i].append(m.group(2)); mode = ('form', i); continue
        m = re.match(r'msgstr "(.*)"$', line)
        if m:
            if val is None: val = []
            val.append(m.group(1)); mode = 'str'; continue
        if line.startswith('"') and line.endswith('"'):
            txt = line[1:-1]
            if mode == 'id' and key is not None: key.append(txt)
            elif mode == 'idp' and plural is not None: plural.append(txt)
            elif mode == 'str' and val is not None: val.append(txt)
            elif isinstance(mode, tuple) and mode[0] == 'form': forms[mode[1]].append(txt)
    flush()
    return d


def parse_json(path):
    data = json.load(open(path, encoding='utf-8-sig'))
    flat = {}
    def walk(node, prefix):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, prefix + '.' + k if prefix else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, '%s[%d]' % (prefix, i))
        elif isinstance(node, str):
            flat[prefix] = {'id': node, 'plural': None, 'str': node, 'strs': [node]}
    walk(data, '')
    return flat


PARSERS = {'.po': parse_po, '.pot': parse_po, '.properties': parse_properties, '.json': parse_json}


def load(path, forced=None):
    if forced:
        return PARSERS['.' + forced](path)
    for suf, fn in PARSERS.items():
        if path.lower().endswith(suf):
            return fn(path)
    # unknown suffix: try properties, then po
    try:
        d = parse_properties(path)
        if d: return d
    except Exception:
        pass
    return parse_po(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source'); ap.add_argument('target')
    ap.add_argument('--format', choices=['po', 'properties', 'json'])
    ap.add_argument('--brace', choices=['icu', 'dollar', 'none'], default='icu',
                    help='icu: {name} counts (default). dollar: only ${name} counts, for formats '
                         'where {Title} is markup (VCMI). none: ignore braces.')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--report')
    a = ap.parse_args()
    global BRACE_MODE
    BRACE_MODE = a.brace
    try:
        src = load(a.source, a.format); tgt = load(a.target, a.format)
    except Exception as e:
        print('parse error: %s' % e, file=sys.stderr); return 2

    missing = [k for k in src if k not in tgt]
    extra = [k for k in tgt if k not in src]
    mismatch, identical, empty, plural_notes = [], [], [], []
    for k, sentry in src.items():
        if k not in tgt: continue
        sv = sentry['plural'] or sentry['id']
        forms = tgt[k].get('strs') or ['']
        tv = tgt[k]['str']
        if not any(f.strip() for f in forms):
            if sv.strip():
                empty.append(k)
            continue
        if sv.strip() == tv.strip():
            identical.append(k)
        ps = placeholders(sv)
        bad = [f for f in forms if placeholders(f) != ps]
        if not bad:
            continue
        # A form may legitimately drop a numeric placeholder when the language writes the count
        # as a word (Arabic dual: "صديقان متّصلان" for two friends). That is a human call, not a
        # failure. What is a failure: no form carries the placeholder at all, or a form asks for
        # an index the source never supplies, which crashes at format time.
        if len(forms) == 1:
            # a single-form message has no grammatical excuse: any difference is a defect
            mismatch.append({'key': k, 'source': ps, 'target': placeholders(forms[0]),
                             'source_text': sv, 'target_text': forms[0],
                             'forms_checked': 1, 'forms_bad': 1,
                             'reason': 'placeholder set differs'})
            continue
        carried = any(set(ps) & set(placeholders(f)) for f in forms)
        src_max = max([int(t.split('$')[0][1:]) for t in ps if '$' in t] or [0])
        index_over = any(int(t.split('$')[0][1:]) > src_max
                         for f in forms for t in placeholders(f) if '$' in t)
        if not carried or index_over:
            mismatch.append({'key': k, 'source': ps, 'target': placeholders(bad[0]),
                             'source_text': sv, 'target_text': bad[0],
                             'forms_checked': len(forms), 'forms_bad': len(bad),
                             'reason': 'no form carries the placeholder' if not carried
                                       else 'a form asks for an index the source does not supply'})
        else:
            plural_notes.append({'key': k, 'source': ps, 'forms_bad': len(bad),
                                 'forms_checked': len(forms), 'example_form': bad[0],
                                 'source_text': sv})

    report = {
        'source_keys': len(src), 'target_keys': len(tgt),
        'missing_in_target': missing, 'extra_in_target': extra,
        'placeholder_mismatch': mismatch, 'empty_translation': empty,
        'plural_form_review': plural_notes,
        'identical_to_source': identical,
        'clean': not (missing or extra or mismatch or empty),
    }
    if a.report:
        json.dump(report, open(a.report, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print('source keys: %d | target keys: %d' % (len(src), len(tgt)))
        print('missing in target: %d' % len(missing))
        print('extra in target:   %d' % len(extra))
        print('placeholder mismatch: %d' % len(mismatch))
        print('empty translation:    %d' % len(empty))
        print('identical to source:  %d (informational)' % len(identical))
        print('plural forms to eyeball: %d (a form may write the number as a word)' % len(plural_notes))
        for m in mismatch[:20]:
            print('  %s\n    source %s\n    target %s' % (m['key'], m['source'], m['target']))
        if len(mismatch) > 20:
            print('  ... %d more (use --json or --report)' % (len(mismatch) - 20))
        print('RESULT:', 'CLEAN' if report['clean'] else 'PROBLEMS')
    return 0 if report['clean'] else 1


if __name__ == '__main__':
    sys.exit(main())
