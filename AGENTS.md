# Agent instructions

This repo builds the images GitLab CI runs at work. `buildah/` is becoming the one CI image for every job in Gitops, k8scontainer and this repo (`$BUILDAH_IMAGE`). `packer-builder/` stays a separate image, outside that standard.

## Rules

- This repo is public. Never commit hostnames, GitLab group paths, runner tags, credentials or CA certificates: they live in CI variables, or in `packer-builder/certs/` (gitignored).
- Bake every tool into the image at build time, each from its official source (Fedora packages, or a copy from the tool's official image or release). Jobs must also work on an offline runner, so nothing installs or downloads at run time.
- Pin base and copied-from images by digest and tools by version, each in an `ARG`. This repo owns the tool versions Gitops and k8scontainer use. One exception: hadolint is the latest GitHub release when the image is built, checked against that release's `checksums.sha256`, and the build fails rather than take an earlier one (#1).
- Builds run buildah rootless (uid 1000, no privileged mode) on the build runner, a Docker-executor GitLab Runner outside Kubernetes, which this repo also owns. Storage is the kernel's overlay through a rootless storage drop-in, with vfs only where the runner's kernel is older than 5.13 (#1).

## Checks

- Lint every changed Dockerfile with `hadolint` and every shell script with `shellcheck`.

## Agent skills

### Issue tracker

GitHub Issues on camusicjunkie/container-images, worked through `gh api` (REST) so it also runs in cloud sessions. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels, each named after its role (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
