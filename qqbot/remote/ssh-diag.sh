#!/bin/sh
echo "=== sshd 监听 ==="
ss -lntp 2>/dev/null | grep -E ':22\b' || echo "(22 未监听)"
echo
echo "=== sshd 生效配置 ==="
sshd -T 2>/dev/null | grep -Ei '^(permitrootlogin|passwordauthentication|pubkeyauthentication|kbdinteractiveauthentication|challengeresponseauthentication|usepam|allowusers|allowgroups|port|permitemptypasswords|maxauthtries|authenticationmethods) ' || echo "(sshd -T 不可用)"
echo
echo "=== 配置文件里的显式设置 ==="
grep -RniE '^[[:space:]]*(PermitRootLogin|PasswordAuthentication|PubkeyAuthentication|AllowUsers|AllowGroups|AuthenticationMethods)' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/ 2>/dev/null || echo "(无显式设置，走默认)"
echo
echo "=== root 密码状态 ==="
passwd -S root 2>/dev/null || echo "(未知)"
echo
echo "=== root authorized_keys ==="
ls -la /root/.ssh 2>/dev/null || echo "(无 /root/.ssh)"
echo
echo "=== 所有可登录用户 ==="
awk -F: '$7 !~ /(nologin|false)$/ {print $1, $3, $7}' /etc/passwd
echo
echo "=== 最近认证失败 ==="
lastb -n 5 2>/dev/null || journalctl -u sshd -n 8 --no-pager 2>/dev/null | tail -8
echo
echo "=== sshd 服务 ==="
systemctl is-active sshd 2>/dev/null; systemctl is-enabled sshd 2>/dev/null
