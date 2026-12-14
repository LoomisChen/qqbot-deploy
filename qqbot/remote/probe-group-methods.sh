#!/bin/sh
python3 - <<'PY'
import json
dom = json.load(open('/opt/qqbot-bot/data/_introspect.json', encoding='utf-8'))
gs = dom['session']['getGroupService']
print('group service methods:', len(gs))
for i in (20, 21, 22, 23, 24, 25):
    print(' ', i, gs[i])
for i in (110, 111, 112, 113, 114, 115, 116, 117):
    print(' ', i, gs[i])
print()
names = [m['name'] for m in gs]
print('name/params:')
print('  '.join(f"{m['name']}({m['params']})" for m in gs
                 if any(k in m['name'].lower() for k in ('join', 'notif', 'invite', 'approve', 'req'))))
PY
