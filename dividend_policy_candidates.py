"""Locate auditable policy text; a keyword is not proof of an active policy."""
import re
import unicodedata

PATTERNS={
    'progressive':r'累進配当|減配を行わない|減配しない|減配をしない',
    'doe':r'(?i:DOE)|株主資本配当率|自己資本配当率|純資産配当率',
    'special':r'特別配当|記念配当|一時的な配当',
    'ordinary':r'普通配当',
    'policy_change':r'配当方針.{0,20}(変更|見直し|撤回|廃止)|株主還元方針.{0,20}(変更|見直し|撤回|廃止)',
}
def extract(text,page):
    text=unicodedata.normalize('NFKC',text)
    result=[]
    for kind,pattern in PATTERNS.items():
        for m in re.finditer(pattern,text):
            snippet=text[max(0,m.start()-100):min(len(text),m.end()+150)]
            result.append(dict(kind=kind,page=page,text=snippet,verified=False))
    return result
