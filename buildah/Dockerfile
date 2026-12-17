ARG BUILDAH_VERSION=v1.43.2

FROM quay.io/buildah/stable:${BUILDAH_VERSION}

# Buildah on Kubernetes runners is more reliable with vfs/chroot because the
# job filesystem is often already overlay-backed.
ENV STORAGE_DRIVER=vfs \
    BUILDAH_FORMAT=docker \
    BUILDAH_ISOLATION=chroot

WORKDIR /workspace

CMD ["buildah", "--version"]
