import ast
from pathlib import Path

base = Path('src')
errors = []
skipped = []

for f in sorted(base.rglob('*.py')):
    if not f.is_file():
        skipped.append((f, 'not a file'))
        continue
    try:
        src = f.read_text(encoding='utf-8')
    except OSError as e:
        skipped.append((f, str(e)))
        continue
    try:
        ast.parse(src)
    except SyntaxError as e:
        errors.append((f, e.lineno, e.msg))

print(f'files checked: {len([f for f in base.rglob("*.py") if f.is_file()])}')
print(f'syntax errors: {len(errors)}')
print(f'skipped (unreadable/non-file): {len(skipped)}')
for f, line, msg in sorted(errors):
    print(f'{f}:line {line}:{msg}')
for f, reason in sorted(skipped):
    print(f'{f}: skipped ({reason})')