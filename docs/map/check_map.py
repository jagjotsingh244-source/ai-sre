"""Checks the map against its own rules. Run it after every change to the map:

    npx -y likec4@1.62.0 export json docs/map -o tmp/map.json && python3 docs/map/check_map.py tmp/map.json
"""
import json, os, re, sys

here = os.path.dirname(os.path.abspath(__file__))
data = json.load(open(sys.argv[1]))
elements, relations, views = data['elements'], list(data['relations'].values()), data['views']
problems = []
def bad(text): problems.append(text)

box_of = lambda ident: '.'.join(ident.split('.')[:2])
ends = lambda rel: (rel['source']['model'], rel['target']['model'])
mechanics = {i: e for i, e in elements.items() if e['kind'] == 'mechanic'}
boxes = {i: e for i, e in elements.items() if e['kind'] in ('box', 'support')}

# Every mechanic: a rule, one step, an arrow, and text that fits
touched = {x for rel in relations for x in ends(rel)}
for i, m in mechanics.items():
    tags = m.get('tags') or []
    text = (m.get('summary') or {}).get('txt', '')
    name_max, text_max = (20, 80) if 'ai' in tags else (24, 110)
    if not text: bad(f'{i}: no summary')
    if len([t for t in tags if t.startswith('step')]) != 1: bad(f'{i}: needs exactly one step, has {tags}')
    if i not in touched: bad(f'{i}: no arrow')
    if len(m['title']) > name_max: bad(f'{i}: name has {len(m["title"])} letters, the limit is {name_max}')
    if len(text) > text_max: bad(f'{i}: summary has {len(text)} letters, the limit is {text_max}')
for i, b in boxes.items():
    line = (b.get('summary') or b.get('description') or {}).get('txt', '') if not b.get('technology') else b['technology']
    card = (b.get('description') or {}).get('txt') or (b.get('description') or {}).get('md') or ''
    if '\n' not in line and len(line) > 42: bad(f'{i}: line under the box has {len(line)} letters, the limit is 42')
    for part in ('Main rule:', 'Can fail:', 'Proof:'):
        if part not in card: bad(f'{i}: the card has no "{part}"')

# Handovers say what is given and what comes back, and the boxes never go round in a circle
graph = {b: set() for b in boxes}
for rel in relations:
    a, b = ends(rel)
    if rel['kind'] != 'handover': continue
    text = json.dumps(rel.get('description') or '')
    if a.startswith('sre.') and b.startswith('sre.'):
        if 'Gives:' not in text or 'Gets:' not in text: bad(f'{a} -> {b}: no Gives and Gets')
        graph[box_of(a)].add(box_of(b))
def circle(box, path):
    if box in path: return path[path.index(box):] + [box]
    for nxt in graph[box]:
        found = circle(nxt, path + [box])
        if found: return found
for b in boxes:
    found = circle(b, [])
    if found: bad('boxes go round in a circle: ' + ' -> '.join(found)); break

# Must-fit links join two boxes, and each one is in a rule picture with at most eight links
fits = {rel['id']: ends(rel) for rel in relations if rel['kind'] == 'fits'}
shown = set()
for name, view in views.items():
    links = [r for e in view['edges'] for r in e.get('relations', []) if r in fits]
    if name.startswith('rule_'):
        shown |= set(links)
        if len(links) > 8: bad(f'{name}: {len(links)} links, the limit is 8')
    for e in view['edges']:
        if (e.get('label') or '').strip() == '[...]': bad(f'{name}: an arrow says [...] ({e["source"]} -> {e["target"]})')
        if not name.startswith('rule_') and e.get('line', 'dashed') != 'solid': bad(f'{name}: a dotted arrow ({e["source"]} -> {e["target"]})')
for i, (a, b) in fits.items():
    if box_of(a) == box_of(b): bad(f'{a} -> {b}: a must-fit link inside one box')
    if i not in shown: bad(f'{a} -> {b}: a must-fit link that no rule picture shows')

# Every mechanic is in the picture of its step
for i, m in mechanics.items():
    step = [t for t in m['tags'] if t.startswith('step')][0][4:]
    if i not in {n['id'] for n in views[f'build_{step}']['nodes']}: bad(f'{i}: missing in build_{step}')

# Every line of the checklist points to a mechanic that exists, with the right step
known = {(boxes[box_of(i)]['title'], m['title']): [t for t in m['tags'] if t.startswith('step')][0][4:] for i, m in mechanics.items()}
checklist, used, lines = os.path.join(here, 'brief-check.md'), set(), 0
if os.path.exists(checklist):
    for row in open(checklist):
        if not row.startswith('|') or row.startswith(('|--', '| ---', '|---')): continue
        cell = row.strip().strip('|').split('|')[-1]
        if re.match(r'\| \d+ \|', row): lines += 1
        for box, name, step in re.findall(r"(?:^|<br>)\s*([A-Z][\w -]+?): (.+?) \((\d)\)", cell):
            if known.get((box, name)) != step: bad(f'checklist: "{box}: {name} ({step})" is not on the map')
            used.add((box, name))
    for key in known:
        if key not in used: bad('not named in the checklist: ' + ': '.join(key))

print(f'{len(boxes)} boxes, {len(mechanics)} mechanics, {len(fits)} must-fit links, {sum(r["kind"] == "handover" for r in relations)} handovers, {len(views)} pictures, {lines} checklist lines')
print('\n'.join('PROBLEM  ' + p for p in problems) or 'ALL FINE')
sys.exit(bool(problems))
