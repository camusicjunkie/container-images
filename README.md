# Container images

This repository builds two container images:

- [`buildah/`](buildah/): the one CI image for every GitLab CI job in Gitops, k8scontainer and this repository. The group variable `$BUILDAH_IMAGE` names it.
- [`packer-builder/`](packer-builder/): a separate image with Packer, govc and Ansible. `packer-builder/certs/` is empty in Git: add your site's CA certificates there before building (see [its README](packer-builder/certs/README.md)).

[`runner/`](runner/) has the configuration template and the [host checks](runner/README.md#host-checks) for the build runner, the server that builds images.

The rest of this file is about the CI image.

## What the CI image contains

Every tool is baked in, works as uid 1000 and needs no network, so a job installs nothing and runs on the build runner or on the offline Kubernetes runner.

| Tool | Source |
|---|---|
| `buildah`, `git`, `python3` and the usual shell tools | the base image, `quay.io/buildah/stable` |
| `curl` and PyYAML | Fedora packages |
| `kubectl`, `flux`, `flux-operator`, and `flux-schema` with its schema catalog | the official `flux-operator-cli` image |
| `tofu` | the official OpenTofu image |
| the tofu providers `hashicorp/kubernetes` and `hashicorp/helm`, for `linux_amd64` | the OpenTofu registry, by `tofu providers mirror` |
| `shellcheck` | the official `koalaman/shellcheck-alpine` image |
| `hadolint` | its GitHub release, checked against a pinned SHA-256 |

The versions are the `ARG`s at the top of [`buildah/Dockerfile`](buildah/Dockerfile), and images and downloads have the digest or checksum they must match beside them. `flux-schema` finds the baked-in catalog by itself: `FLUX_SCHEMA_CONFIG` names a config that points at it. The image has no entrypoint, so GitLab can run a job's script in it.

### tofu providers

The image decides the provider versions. `TF_CLI_CONFIG_FILE` names a config that makes the image's own folder tofu's only provider source, so `tofu init` never contacts a registry. The image carries one version of each provider, and every job in Gitops gets that one. A configuration whose constraint excludes it fails at `tofu init`.

To update a provider, change `TOFU_KUBERNETES_VERSION` or `TOFU_HELM_VERSION` in the Dockerfile and rebuild. Gitops changes nothing unless its constraint excludes the new version, or it commits a `.terraform.lock.hcl`, whose versions must then match.

## Rootless builds

The image builds other images as uid 1000 without privileged mode. The container it runs in needs two things:

- **`seccomp=unconfined`.** Docker's default profile blocks the user namespaces that rootless buildah needs.
- **A volume at `/home/build/.local/share/containers`**, buildah's storage. The kernel's overlay can't sit on the container's own overlay root.

Jobs set `STORAGE_DRIVER: overlay`, which is the kernel's own overlay. It works in a user namespace from Linux 5.13.

On an older kernel, a job needs all of these instead:

```yaml
STORAGE_DRIVER: vfs
STORAGE_OPTS: overlay.mount_program=/usr/bin/fuse-overlayfs
```

and the device `/dev/fuse` in its container (`devices = ["/dev/fuse"]` in the runner's configuration, `--device /dev/fuse` by hand). `vfs` alone isn't enough: buildah 1.46.1 puts an overlay over the build context whatever the storage driver is, so it needs `fuse-overlayfs` where the kernel can't do it. `vfs` also uses more than twice the disk.

## Build and test it by hand

You need Docker and Internet access. The build itself runs rootless in the plain base image, with this image's storage setting mounted into it:

```sh
mkdir -p out && chmod 777 out
docker run --rm --user 1000 --security-opt seccomp=unconfined \
  --volume /home/build/.local/share/containers \
  --volume "$PWD/buildah/30-native-overlay.conf:/etc/containers/storage.rootless.conf.d/30-native-overlay.conf:ro" \
  --volume "$PWD/buildah:/src:ro" --volume "$PWD/out:/out" \
  "quay.io/buildah/stable@$(sed -n 's/^ARG BUILDAH_DIGEST=//p' buildah/Dockerfile)" \
  sh -c 'buildah build --tag ci-image /src && buildah push ci-image docker-archive:/out/ci-image.tar:ci-image:test'
docker load --input out/ci-image.tar
```

Then run the self-test in it, the way a job runs:

```sh
docker run --rm --network none --user 1000 --security-opt seccomp=unconfined \
  --volume /home/build/.local/share/containers \
  ci-image:test ci-selftest
```

[`ci-selftest`](buildah/ci-selftest) is part of the image. It runs every check, reports each result and exits non-zero if any failed. It takes the versions to expect from the image's own recipe, and it checks for the `overlay` storage driver unless `STORAGE_DRIVER` says otherwise: on a kernel older than 5.13, pass the settings above with `--env` and `--device`.

Lint what you change: `hadolint buildah/Dockerfile`, and `shellcheck` for shell scripts.

## Rebuild the image

**A normal rebuild** starts by moving every pin to its latest stable release:

```sh
python3 buildah/update-pins.py
git diff
```

Run it on a machine with Internet access, Python 3 and Docker or Podman; no pipeline runs it. It prints each change as old → new and rewrites only the `ARG`s in the Dockerfile. If any lookup fails, it changes nothing. Review the change, commit it and push: the pipeline builds the image and tests that the new versions work together. `tofu` and its providers change real clusters, and the self-test can't show how a new version behaves there, so read their release notes.

**To hold one tool back**, set its pin back before you commit. A version and its `_DIGEST` or `_SHA256` go together. `git restore --patch buildah/Dockerfile` offers each group of changes in turn. `FLUX_OPERATOR_VERSION`, `FLUX_OPERATOR_CLI_DIGEST`, `FLUX_VERSION` and `KUBECTL_VERSION` describe one image, so hold all four back together.

**A rebuild that keeps the versions**, such as for a Dockerfile fix, skips the script. Fedora is the one source that drops old packages: if the build can't find the pinned `curl` or PyYAML any more, move only that pin.

## The pipeline

[`.gitlab-ci.yml`](.gitlab-ci.yml) has three jobs, all on the [build runner](runner/README.md):

1. `build` runs in the released `$BUILDAH_IMAGE`, builds the image and pushes it to the Harbor project `candidate`.
2. `selftest` runs `ci-selftest` in that candidate.
3. `publish`, on the default branch only, copies the tested candidate to the release project. It fails if the released digest differs from the tested one.

Each job names the image by the digest the job before it reported, so overlapping pipelines can't mix up their candidates.

A release changes nothing for other jobs yet. The last line of `publish` prints the new image as `<image>:<tag>@<digest>`: set the group variable `BUILDAH_IMAGE` to it, and every job in the three repositories uses it. To go back, set the earlier value.

### CI/CD variables

GitLab's Harbor integration sets the `HARBOR_*` variables. If this project inherits the integration from its group, open **Settings > Integrations > Harbor** here and choose custom settings, so that the release project and its robot account apply to this project only:

| Variable | Field in the integration | What it holds |
|---|---|---|
| `HARBOR_HOST` | Harbor URL | Harbor's hostname, which GitLab takes from the URL |
| `HARBOR_PROJECT` | Harbor project name | the Harbor project that holds released images |
| `HARBOR_USERNAME` | Harbor username | a Harbor robot account that can pull from and push to `candidate` and the release project. It must be a system robot account, because a project's own one can't reach a second project |
| `HARBOR_PASSWORD` | Harbor password | the robot account's secret |

Set the others under **Settings > CI/CD > Variables**:

| Variable | What it holds |
|---|---|
| `BUILDAH_IMAGE` | the released CI image. A group variable, shared by the three repositories |
| `BUILD_RUNNER_TAG` | the build runner's tag |
| `DOCKER_AUTH_CONFIG` | a Docker `config.json` with a Harbor login, so the runner can pull the job images. Not needed if both projects are public in Harbor |

Every branch builds and pushes a candidate, so don't mark these as protected unless all branches are.

### The first image

The pipeline runs in a released image, so the first one is built by hand. [Build it and run the self-test](#build-and-test-it-by-hand), then push it with your own values and set `BUILDAH_IMAGE` to the result:

```sh
docker login "$HARBOR_HOST"
docker tag ci-image:test "$HARBOR_HOST/$HARBOR_PROJECT/buildah:first"
docker push "$HARBOR_HOST/$HARBOR_PROJECT/buildah:first"
```
