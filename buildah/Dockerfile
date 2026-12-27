# The one CI image for every job in Gitops, k8scontainer and this repository
# ($BUILDAH_IMAGE). See README.md.

# Every version is stated once, here, with the digest or checksum it must match.
ARG BUILDAH_VERSION=1.46.1
ARG BUILDAH_DIGEST=sha256:50124839f55e07941d6561c5461889ab6d6509abb941fdee3224d53d56c0c92d
ARG SHELLCHECK_VERSION=0.12.0
ARG SHELLCHECK_DIGEST=sha256:6c27438a73fe4eefccc8ec6043f212f3fa13c29d7588abc24338ecd11c4245dd
ARG HADOLINT_VERSION=2.17.0
ARG HADOLINT_SHA256=f6b18723466c74b16396a3d9a7018a7822592978a7246ddb6f4e2de1357706b3

FROM docker.io/koalaman/shellcheck-alpine:v${SHELLCHECK_VERSION}@${SHELLCHECK_DIGEST} AS shellcheck

FROM quay.io/buildah/stable:v${BUILDAH_VERSION}@${BUILDAH_DIGEST}

COPY --from=shellcheck /bin/shellcheck /usr/local/bin/shellcheck

ARG HADOLINT_VERSION
ARG HADOLINT_SHA256
ADD --checksum=sha256:${HADOLINT_SHA256} --chmod=0755 \
    https://github.com/hadolint/hadolint/releases/download/v${HADOLINT_VERSION}/hadolint-linux-x86_64 \
    /usr/local/bin/hadolint

# --chmod, because GitLab Runner checks files out world-writable.
COPY --chmod=0644 30-native-overlay.conf /etc/containers/storage.rootless.conf.d/
COPY --chmod=0755 ci-selftest /usr/local/bin/

# The versions ci-selftest expects each tool to report.
ARG BUILDAH_VERSION
ARG SHELLCHECK_VERSION
RUN mkdir -p /usr/local/share/ci-image && \
    printf '%s\n' \
        "BUILDAH_VERSION=${BUILDAH_VERSION}" \
        "SHELLCHECK_VERSION=${SHELLCHECK_VERSION}" \
        "HADOLINT_VERSION=${HADOLINT_VERSION}" \
        >/usr/local/share/ci-image/versions

ENV BUILDAH_FORMAT=docker

# The base's `build` user, by number so that Kubernetes can tell it isn't root.
USER 1000
WORKDIR /workspace

CMD ["buildah", "--version"]
