# -----------------------------
# Stage 1: Build & Packaging
# -----------------------------
ARG BASE_IMAGE=debian
ARG BASE_TAG=trixie-slim
FROM ${BASE_IMAGE}:${BASE_TAG} AS builder

USER 0
ENV DEBIAN_FRONTEND=noninteractive

# Install core build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl git gnupg jq lsb-release openssh-client python3 python3-pip python3-venv sed unzip wget whois xorriso && \
    rm -rf /var/lib/apt/lists/*

# Install HashiCorp Packer binary
RUN wget -O - https://apt.releases.hashicorp.com/gpg | gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com bookworm main" | tee /etc/apt/sources.list.d/hashicorp.list && \
    apt-get update && apt-get install -y --no-install-recommends packer && \
    rm -rf /var/lib/apt/lists/*

# Install VMware govc CLI
ARG GOVC_VERSION="v0.48.1"
RUN curl -L -s "https://github.com/vmware/govmomi/releases/download/${GOVC_VERSION}/govc_Linux_x86_64.tar.gz" | tar -xz -C /usr/local/bin govc && \
    chmod +x /usr/local/bin/govc

# Pre-install Packer plugins into standard directory
RUN packer plugins install github.com/hashicorp/ansible && \
    packer plugins install github.com/hashicorp/vsphere && \
    packer plugins install github.com/ethanmdavidson/git && \
    packer plugins install github.com/xenserver/xenserver 1.0.0

# Build isolated Python virtual environment and install Ansible collections
COPY requirements.yml /tmp/requirements.yml
RUN python3 -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir ansible-core ansible-lint pywinrm requests pyvmomi pytest-testinfra && \
    /opt/venv/bin/ansible-galaxy collection install -r /tmp/requirements.yml -p /usr/share/ansible/collections && \
    rm -f /tmp/requirements.yml

# -----------------------------
# Stage 2: Hardened Runtime Target
# -----------------------------
ARG BASE_IMAGE=dhi.io/debian-base
ARG BASE_TAG=trixie
FROM ${BASE_IMAGE}:${BASE_TAG}

USER 0
ENV DEBIAN_FRONTEND=noninteractive

# Internal CA certificate installation
COPY certs/ /usr/local/share/ca-certificates/
COPY certs/ /opt/certs/

RUN if [ -d /usr/local/share/ca-certificates ] && [ -f /etc/ssl/certs/ca-certificates.crt ]; then \
    cat /usr/local/share/ca-certificates/*.crt >> /etc/ssl/certs/ca-certificates.crt 2>/dev/null || true; \
    fi

# Install minimal runtime execution utilities
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl git jq openssh-client python3 unzip whois xorriso && \
    update-ca-certificates && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* && \
    git config --system --add safe.directory '*'

# Copy compiled binaries and virtual environment from builder stage
COPY --from=builder /usr/bin/packer /usr/bin/packer
COPY --from=builder /usr/local/bin/govc /usr/local/bin/govc
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /usr/share/ansible/collections /usr/share/ansible/collections

# Create non-root unprivileged build user
RUN groupadd --gid 1000 packer && \
    useradd --uid 1000 --gid 1000 -rm -d /home/packer -s /bin/bash packer

# Copy pre-cached Packer plugins and assign proper ownership
COPY --from=builder --chown=packer:packer /root/.config/packer/plugins /home/packer/.config/packer/plugins

# Configure global environment paths and permissions
RUN chmod -R a+rX /opt/certs /usr/share/ansible/collections /opt/venv

ENV PATH="/opt/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV PACKER_PLUGIN_PATH="/home/packer/.config/packer/plugins"

USER packer
WORKDIR /home/packer

ENTRYPOINT ["/usr/bin/packer"]
CMD ["--version"]
