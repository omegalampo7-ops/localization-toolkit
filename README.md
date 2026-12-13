# localization-toolkit

أدوات تثبت إن التعريب كامل، بدل ما تقوله.

Three small tools that turn "we reviewed every line" into a command that fails when it is not true.
They are format-agnostic enough for real games: `.properties`, gettext `.po`/`.pot`, and `.json`.

## 1. check_placeholders.py — no key may lose or gain a placeholder

Compares the count and kind of every placeholder between the source and the translation, key by key:
`%s`, `%1$d`, `%d`, `%%`, and ICU `{name}`. It understands gettext plural forms (`msgstr[0..n]`) and
checks each form separately. A `%` that follows a letter or digit is prose ("50% off") and is not
counted; a hex colour such as `%ff0000` is not a format spec either.

```
python3 check_placeholders.py english.properties arabic.properties
python3 check_placeholders.py source.pot target.po --json --report out.json
python3 check_placeholders.py en.json ar.json --format json
```

Exit code 1 when anything is missing, extra, mismatched, or left empty.

**A real defect it caught.** SuperTuxKart 1.4 ships an Arabic translation written by volunteers.
Three plural entries had `%d` in the English and in three of the six Arabic plural forms, but not in
the other three — so the player reads "لديك طلبات صداقة جديدة!" with no number:

```
You have %d new friend request!   ->  Arabic forms 1,2,3 dropped the number
%d friend is now online.          ->  same
Found %d wiimote                  ->  same
```

That is the class of bug no reviewer sees by reading the Arabic alone, because the Arabic reads fine.
It only shows when the string is compared against its source.

## 2. check_glossary.py — one term per concept

The glossary is a TSV, one row per concept:

```
concept_id	en	ar	scope	status	note
core	core	النواة		approved	نواة was rejected: the game means the physical core block
```

Checks four things: adherence inside each rule's scope, the same Arabic term used for two different
concepts, one English term mapped to more than one Arabic term, and stale rows no source string uses.

```
python3 check_glossary.py glossary.tsv english.properties arabic.properties
```

## 3. review_batches.py — coverage as a fact

```
python3 review_batches.py init english.properties arabic.properties --out review --size 60
python3 review_batches.py status --out review --verify
python3 review_batches.py close  --out review --batch 3 --note "checked terms and length"
```

`status --verify` exits 1 if any source key is in no batch, appears in two batches, or a batch is
still open. Every batch file carries the key, the source text, the current translation, and a
verdict column, so a reviewer sees the source next to the target instead of the target alone.

## What a batch review covers

1. meaning matches the source, not a literal word-for-word rendering
2. placeholders, as `check_placeholders.py` reports them
3. the term from the glossary
4. register: formal or colloquial according to the key's domain
5. line length that fits the interface

## Requirements

Python 3.8+. No third-party packages.

## License

MIT.
