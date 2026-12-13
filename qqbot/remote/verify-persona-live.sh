#!/bin/sh
echo "=== 容器内 personas.json 的 default.name ==="
docker exec qqbot-group python -c "import json;d=json.load(open('/app/personas.json'));print('name=',d['default']['name']);print('prob=',d['default']['reply_prob'])"
docker exec qqbot-group ls -l --time-style=+%H:%M:%S /app/personas.json
echo
echo "=== 运行时实际生效的人设（导入模块计算）==="
docker exec qqbot-group python -c "
import sys; sys.path.insert(0,'/app')
import onebot_bot as B
p = B.persona_for('100000001')
print('name=', p['name'], '| prob=', p['reply_prob'], '| interval=', p['min_interval'])
print('owner=', sorted(B.OWNER_QQ), '| search=', B.ENABLE_SEARCH)
"
echo
echo "=== 最近日志 ==="
docker logs --tail 6 qqbot-group 2>&1 | tr -d '\r'
