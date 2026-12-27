# The one CI image for every job in Gitops, k8scontainer and this repository
# ($BUILDAH_IMAGE). See README.md.

# Every version is stated once, here, with the digest or checksum it must match.
ARG BUILDAH_VERSION=1.46.1
ARG BUILDAH_DIGEST=sha256:50124839f55e07941d6561c5461889ab6d6509abb941fdee3224d53d56c0c92d
# Fedora packages, from the base's Fedora release.
ARG CURL_VERSION=8.21.0
ARG PYYAML_VERSION=6.0.3
# One image ships flux-operator, flux, kubectl and flux-schema with its catalog.
# FLUX_VERSION and KUBECTL_VERSION state what it ships; they select nothing.
ARG FLUX_OPERATOR_VERSION=0.65.0
ARG FLUX_OPERATOR_CLI_DIGEST=sha256:c3ce26a1767542caac39fcae804423cbeda3e599df0d934056dedb5665134d34
ARG FLUX_VERSION=2.10.2
ARG KUBECTL_VERSION=1.37.4
ARG SHELLCHECK_VERSION=0.12.0
ARG SHELLCHECK_DIGEST=sha256:6c27438a73fe4eefccc8ec6043f212f3fa13c29d7588abc24338ecd11c4245dd
ARG HADOLINT_VERSION=2.17.0
ARG HADOLINT_SHA256=f6b18723466c74b16396a3d9a7018a7822592978a7246ddb6f4e2de1357706b3

FROM docker.io/koalaman/shellcheck-alpine:v${SHELLCHECK_VERSION}@${SHELLCHECK_DIGEST} AS shellcheck

FROM ghcr.io/controlplaneio-fluxcd/flux-operator-cli:v${FLUX_OPERATOR_VERSION}@${FLUX_OPERATOR_CLI_DIGEST} AS flux-operator-cli

FROM quay.io/buildah/stable:v${BUILDAH_VERSION}@${BUILDAH_DIGEST}

ARG CURL_VERSION
ARG PYYAML_VERSION
RUN dnf install -y --setopt=install_weak_deps=False \
        "curl-${CURL_VERSION}" \
        "python3-pyyaml-${PYYAML_VERSION}" && \
    dnf clean all

COPY --from=flux-operator-cli --chown=0:0 \
    /usr/local/bin/flux /usr/local/bin/flux-operator /usr/local/bin/flux-schema /usr/local/bin/kubectl \
    /usr/local/bin/
COPY --from=flux-operator-cli --chown=0:0 /catalog /catalog
COPY --from=shellcheck /bin/shellcheck /usr/local/bin/shellcheck

ARG HADOLINT_VERSION
ARG HADOLINT_SHA256
ADD --checksum=sha256:${HADOLINT_SHA256} --chmod=0755 \
    https://github.com/hadolint/hadolint/releases/download/v${HADOLINT_VERSION}/hadolint-linux-x86_64 \
    /usr/local/bin/hadolint

# --chmod, because GitLab Runner checks files out world-writable.
COPY --chmod=0644 30-native-overlay.conf /etc/containers/storage.rootless.conf.d/
COPY --chmod=0644 flux-schema.yaml /etc/
COPY --chmod=0755 ci-selftest /usr/local/bin/

# The versions ci-selftest expects each tool to report.
ARG BUILDAH_VERSION
ARG FLUX_OPERATOR_VERSION
ARG FLUX_VERSION
ARG KUBECTL_VERSION
ARG SHELLCHECK_VERSION
RUN mkdir -p /usr/local/share/ci-image && \
    printf '%s\n' \
        "BUILDAH_VERSION=${BUILDAH_VERSION}" \
        "CURL_VERSION=${CURL_VERSION}" \
        "PYYAML_VERSION=${PYYAML_VERSION}" \
        "FLUX_OPERATOR_VERSION=${FLUX_OPERATOR_VERSION}" \
        "FLUX_VERSION=${FLUX_VERSION}" \
        "KUBECTL_VERSION=${KUBECTL_VERSION}" \
        "SHELLCHECK_VERSION=${SHELLCHECK_VERSION}" \
        "HADOLINT_VERSION=${HADOLINT_VERSION}" \
        >/usr/local/share/ci-image/versions

ENV BUILDAH_FORMAT=docker \
    FLUX_SCHEMA_CONFIG=/etc/flux-schema.yaml

# The base's `build` user, by number so that Kubernetes can tell it isn't root.
USER 1000
WORKDIR /workspace

CMD ["buildah", "--version"]
