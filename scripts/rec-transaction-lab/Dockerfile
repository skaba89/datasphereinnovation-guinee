# Engine, Compose and Python versions of the REC host.
# Disposable private Docker daemon. Never attach the host socket or host paths of a live server.
FROM docker:29.1.3-dind AS engine
FROM docker/compose-bin:v2.40.3 AS compose
FROM python:3.14-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends iptables iproute2 procps ca-certificates >/dev/null && rm -rf /var/lib/apt/lists/*
COPY --from=engine /usr/local/bin/ /usr/bin/
COPY --from=compose /docker-compose /usr/libexec/docker/cli-plugins/docker-compose
RUN pip install --no-cache-dir -q cryptography==50.0.0
VOLUME /var/lib/docker
