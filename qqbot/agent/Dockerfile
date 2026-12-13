FROM dsh-agent:local
LABEL purpose="cloud DSH agent for the QQ bot (headless + HTTP run API)"
COPY server.mjs /opt/agent/server.mjs
COPY qqbotctl.mjs /usr/local/bin/qqbotctl
RUN chmod +x /usr/local/bin/qqbotctl
WORKDIR /data/work
EXPOSE 7788
ENTRYPOINT ["node", "/opt/agent/server.mjs"]
