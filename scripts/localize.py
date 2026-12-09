"""Offline validation for source-owned locale files."""
import re, unicodedata

def check(source,target):
    if isinstance(target,str) and re.search(r'<\s*[/!?]?[A-Za-z]',target) and not re.search(r'<\s*[/!?]?[A-Za-z]',source):raise ValueError('Unexpected markup in translated text')
    if not isinstance(target,str) or not target.strip() or len(target)>max(100,len(source)*8):raise ValueError('Empty or implausibly long translation')
    if any(unicodedata.category(c)=='Cc' and c not in '\n\r\t' for c in target):raise ValueError('Unexpected control character')
    for token in re.findall(r'https?://[^\s<>]+|[\w.-]+\.(?:dll|dat|so|wasm|apk|ipa|cs)\b|\b(?:IL2CPP|CPP2IL|WASM|WebAssembly|Unity|Ghidra|ARM64|APK|IPA)\b',source):
        if token.casefold() not in target.casefold():raise ValueError('Protected token missing: '+token)
    if sorted(re.findall(r'\d+(?:[.,]\d+)*',source))!=sorted(re.findall(r'\d+(?:[.,]\d+)*',target)):raise ValueError('Numeric tokens changed')
    return target

