from pathlib import Path
import re
root=Path(__file__).resolve().parents[1]/'firebase/web'
html=(root/'index.html').read_text(encoding='utf-8');js=(root/'app.js').read_text(encoding='utf-8')
ids=re.findall(r'id="([^\"]+)"',html)
assert len(ids)==len(set(ids)), 'Duplicate HTML element IDs'
used=set(re.findall(r"\$\('([^']+)'\)",js))
assert not used-set(ids), 'Missing page elements: '+str(used-set(ids))
print('PASS: every static JavaScript element reference exists exactly once in the page')
