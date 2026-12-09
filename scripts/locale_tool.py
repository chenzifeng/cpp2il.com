"""Prepare, verify and assemble source-owned locale translation packs.

Translation packs are produced out of tree (``locales/_work``) and only the
validated ``locales/<code>.json`` files are kept in the repository.  The tool
does not call any network service.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from site_build import BY, CORE, NONLEGAL, dump, fingerprint, inputs  # noqa: E402
from localize import check  # noqa: E402

WORK = ROOT / "locales" / "_work"
SOURCE = WORK / "source"
OUT = WORK / "out"
CHUNK_COUNT = 8

# Tokens that legitimately stay in Latin/English form in every translation.
PROTECTED = {
    "cpp2il", "unity", "unity3d", "il2cpp", "c", "c++", "c#", "apk", "ipa",
    "webgl", "webassembly", "wasm", "gameassembly", "dll", "libil2cpp", "so",
    "global-metadata", "dat", "assembly-csharp", "elf", "pe", "mach-o",
    "arm64", "arm32", "armv8", "armv7", "x86", "x64", "abi", "ast", "sdk",
    "api", "json", "html", "url", "ghidra", "ida", "pro", "dnspy", "ilspy",
    "il2cppdumper", "hybridclr", "lua", "xlua", "puerts", "ilruntime",
    "bilibili", "youtube", "feishu", "faq", "ios", "macos", "windows",
    "android", "linux", "http", "https", "mono", "mscorlib",
    "mono.security", "il2cppdummydll", "mach", "wasmtime", "llvm", "pe",
    "prefab", "assetbundle", "shader", "utf", "sdk", "cpu", "gpu",
}
STOPWORDS = {
    "a", "an", "and", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "its", "of", "on", "or", "the", "to", "with", "your", "our",
    "you", "we", "this", "that", "these", "those", "any", "all", "no",
    "not", "if", "then", "than", "so", "such", "may", "can", "must", "will",
    "should", "would", "has", "have", "had", "do", "does", "did", "use",
    "used", "using", "into", "over", "under", "via", "per", "also", "only",
    "more", "most", "less", "very", "own", "new", "same", "other", "each",
    "they", "them", "their", "there", "here", "what", "which", "who",
    "when", "where", "why", "how", "about", "after", "before", "between",
    "during", "without", "within", "through", "against", "because",
}
IDENTIFIERS = (
    "词元（广州）技术研究有限公司",
    "粤ICP备2026169542号",
    "粤公网安备44011102485470号",
)
LABELS_KEPT = {"中", "中文", "EN"}
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'’\-]*")
SPACE_RE = re.compile(r"^\s|\s$")


def units():
    unit_map = inputs("en", CORE)
    nonlegal = set(inputs("en", NONLEGAL))
    return [
        {"key": key, "text": text, "legal": key not in nonlegal}
        for key, text in unit_map.items()
    ]


def split(items):
    total = sum(len(item["text"]) for item in items)
    target = max(1, total // CHUNK_COUNT)
    chunks, current, size = [], [], 0
    for item in items:
        current.append(item)
        size += len(item["text"])
        if size >= target and len(chunks) < CHUNK_COUNT - 1:
            chunks.append(current)
            current, size = [], 0
    if current:
        chunks.append(current)
    return chunks


def manifest():
    rows, chunks = [], split(units())
    for index, chunk in enumerate(chunks, 1):
        name = f"chunk-{index:02d}.json"
        for item in chunk:
            rows.append({**item, "chunk": name})
    return rows


def cmd_prep(_args):
    if SOURCE.exists():
        for old in SOURCE.glob("chunk-*.json"):
            old.unlink()
    SOURCE.mkdir(parents=True, exist_ok=True)
    rows = manifest()
    chunks = {}
    for row in rows:
        chunks.setdefault(row["chunk"], {})[row["key"]] = row["text"]
    for name, payload in chunks.items():
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        (SOURCE / name).write_text(text, encoding="utf-8", newline="\n")
    WORK.mkdir(parents=True, exist_ok=True)
    text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    (WORK / "units.json").write_text(text, encoding="utf-8", newline="\n")
    print(f"Prepared {len(rows)} units in {len(chunks)} chunks under {SOURCE.relative_to(ROOT)}")


def load_expected():
    path = WORK / "units.json"
    if not path.exists():
        raise SystemExit("Missing locales/_work/units.json; run: python -X utf8 scripts/locale_tool.py prep")
    expected = json.loads(path.read_text(encoding="utf-8"))
    current = manifest()
    if [(r["key"], r["text"], r["chunk"]) for r in expected] != [
        (r["key"], r["text"], r["chunk"]) for r in current
    ]:
        raise SystemExit("Source units changed since prep; re-run: python -X utf8 scripts/locale_tool.py prep")
    return expected


def significant_words(text):
    words = [
        word.casefold()
        for word in WORD_RE.findall(text)
        if len(word) >= 2 and word.casefold() not in PROTECTED
    ]
    return [word for word in words if word not in STOPWORDS]


def same_as_source(source, target):
    if source in LABELS_KEPT:
        return False
    if " ".join(source.split()).casefold() != " ".join(target.split()).casefold():
        return False
    words = significant_words(source)
    if len(words) >= 2:
        return "Untranslated (identical to English source)"
    if len(words) == 1 and len(source) >= 4:
        return "Likely untranslated (single English word kept)"
    return False


def validate(unit, target):
    errors = []
    if not isinstance(target, str):
        return ["Translation is not a string"], []
    try:
        check(unit["text"], target)
    except ValueError as exc:
        errors.append(str(exc))
    source = unit["text"]
    if source.startswith(" ") and not target.startswith(" "):
        errors.append("Leading space missing")
    if source.endswith(" ") and not target.endswith(" "):
        errors.append("Trailing space missing")
    for identifier in IDENTIFIERS:
        if identifier in source and identifier not in target:
            errors.append("Protected identifier missing: " + identifier)
    warnings = []
    same = same_as_source(source, target)
    if same:
        if len(significant_words(source)) >= 2:
            errors.append(same)
        else:
            warnings.append(same)
    return errors, warnings


def collect(code):
    rows = load_expected()
    expected = {}
    for row in rows:
        expected.setdefault(row["chunk"], []).append(row)
    translations, errors = {}, []
    warnings = 0
    for chunk, items in expected.items():
        path = OUT / code / chunk
        if not path.exists():
            errors.append(f"[{chunk}] missing output file {path.relative_to(ROOT)}")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"[{chunk}] invalid JSON: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"[{chunk}] output must be a JSON object")
            continue
        keys = [item["key"] for item in items]
        missing = [key for key in keys if key not in data]
        extra = [key for key in data if key not in set(keys)]
        for key in missing:
            errors.append(f"[{chunk}] missing key {key[:90]!r}")
        for key in extra:
            errors.append(f"[{chunk}] unexpected key {key[:90]!r}")
        for item in items:
            key = item["key"]
            if key not in data:
                continue
            problems, notes = validate(item, data[key])
            for problem in problems:
                errors.append(f"[{chunk}] {key[:90]!r}: {problem}")
            warnings += len(notes)
            if not problems:
                translations[key] = data[key]
    return rows, translations, errors, warnings


def cmd_verify(args):
    _rows, translations, errors, warnings = collect(args.code)
    if errors:
        print(f"FAIL {args.code}: {len(errors)} error(s), {len(translations)} valid translation(s), {warnings} warning(s)")
        for error in errors[:120]:
            print("  " + error)
        if len(errors) > 120:
            print(f"  ... {len(errors) - 120} more error(s)")
        return 1
    print(f"PASS {args.code}: {len(translations)} of {len(translations)} units valid, {warnings} warning(s)")
    return 0


def cmd_assemble(args):
    code = args.code
    if code not in BY:
        raise SystemExit(f"Unknown locale: {code}")
    if BY[code]["source"] != "en":
        raise SystemExit(f"{code} does not use the English source; assemble it with its own workflow")
    rows, translations, errors, warnings = collect(code)
    if errors:
        print(f"FAIL {code}: {len(errors)} error(s); not writing locales/{code}.json")
        for error in errors[:40]:
            print("  " + error)
        return 1
    nonlegal = inputs("en", NONLEGAL)
    missing = [key for key in nonlegal if key not in translations]
    if missing:
        print(f"FAIL {code}: {len(missing)} nonlegal unit(s) missing")
        return 1
    data = {
        "approved": None,
        "bundled_nonlegal": fingerprint(nonlegal, translations),
        "key_format": "english-source-v2",
        "provenance": "assistant-authored translation; structural checks only; legal pending operator review",
        "source_language": "en",
        "translations": {key: translations[key] for key in sorted(translations)},
    }
    dump(ROOT / "locales" / f"{code}.json", data)
    print(f"Wrote locales/{code}.json: {len(translations)} translations, {warnings} warning(s)")
    from site_build import bundled_nonlegal_ready
    print(f"bundled_nonlegal_ready({code}) = {bundled_nonlegal_ready(code)}")
    return 0


def cmd_status(_args):
    rows = load_expected()
    by_chunk = {}
    for row in rows:
        by_chunk.setdefault(row["chunk"], []).append(row["key"])
    done = []
    for code, meta in BY.items():
        if meta["source"] != "en" or code == "en":
            continue
        chunks = sorted(p.name for p in (OUT / code).glob("chunk-*.json")) if (OUT / code).exists() else []
        complete = len(chunks) == len(by_chunk)
        done.append((code, len(chunks), len(by_chunk), complete))
    for code, have, need, complete in done:
        print(f"{code:6} {have}/{need} chunks {'OK' if complete else ''}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prep", help="write source chunks")
    prep.set_defaults(func=cmd_prep)
    verify = sub.add_parser("verify", help="validate a language pack")
    verify.add_argument("code")
    verify.set_defaults(func=cmd_verify)
    assemble = sub.add_parser("assemble", help="write locales/<code>.json after validation")
    assemble.add_argument("code")
    assemble.set_defaults(func=cmd_assemble)
    status = sub.add_parser("status", help="show pack progress")
    status.set_defaults(func=cmd_status)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
