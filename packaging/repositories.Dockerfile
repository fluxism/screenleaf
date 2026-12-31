FROM debian:trixie-slim
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y apt-utils createrepo-c rpm-common && rm -rf /var/lib/apt/lists/*
