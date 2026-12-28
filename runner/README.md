# The build runner

The build runner is a Linux server with Docker and Internet access, registered as a GitLab Runner with the Docker executor. It runs the jobs that build images, rootless and without privileged mode. To set one up:

1. Do the host checks below.
2. In GitLab, create a runner with the tag you use for `BUILD_RUNNER_TAG`, and copy its authentication token.
3. Copy [`config.toml`](config.toml) to `/etc/gitlab-runner/config.toml`, replace each `<placeholder>`, and restart the runner. If the server already has runners, add only the `[[runners]]` part.

Keep the filled-in file on the server. This repository is public.

## Host checks

```sh
cat /etc/photon-release; uname -r
sysctl user.max_user_namespaces
sysctl kernel.unprivileged_userns_clone 2>/dev/null || echo "no such setting"
getenforce 2>/dev/null || echo "no SELinux tools"
docker info --format '{{.SecurityOptions}} {{.Driver}} {{.DockerRootDir}}'
df -hT "$(docker info --format '{{.DockerRootDir}}')"
```

| Check | Good | Otherwise |
|---|---|---|
| Photon version and kernel | Photon 5, kernel 5.13 or later | Photon 4 has kernel 5.10, which can't mount the kernel's overlay in a user namespace. Use the [vfs settings](#kernels-older-than-513), or upgrade. |
| `user.max_user_namespaces` | above 0; thousands is normal | Rootless builds can't start. Set `user.max_user_namespaces = 15000` in a file in `/etc/sysctl.d/` and run `sysctl --system`. |
| `kernel.unprivileged_userns_clone` | `1`, or no such setting | With `0`, only root can create user namespaces, so rootless builds stop with `unshare(CLONE_NEWUSER): Operation not permitted`. Set `kernel.unprivileged_userns_clone = 1` in a file in `/etc/sysctl.d/` and run `sysctl --system`. This lets every local user create user namespaces, so check it against your site's hardening rules first. |
| SELinux | `Disabled`, `Permissive` or no SELinux tools | With `Enforcing`, run the self-test below. If it fails on a mount, add `"label=disable"` to `security_opt`. |
| Docker's security options (first field) | `seccomp`, without `apparmor` | Docker's AppArmor profile blocks mounts. If `apparmor` is listed, add `"apparmor=unconfined"` to `security_opt`. |
| Docker's storage driver (second field) | `overlay2` or `overlayfs` | With `vfs` or `devicemapper`, move Docker to `overlay2` first. |
| File system under Docker's root directory | `ext4`, or `xfs` made with `ftype=1` (see `xfs_info`) | Overlay storage can't sit on it. Give Docker's root directory a volume with one of these. |
| Free disk there | what [Disk](#disk) says, plus room for the job images | Enlarge the volume, or lower `concurrent`. |

The self-test is the real proof. Run it on the server with the options from the main README's ["Build and test it by hand"](../README.md#build-and-test-it-by-hand), before you register the runner.

## Kernels older than 5.13

Kernels older than 5.13 (Photon 4) need `STORAGE_DRIVER: vfs`, and `vfs` alone isn't enough, because buildah still puts an overlay over the build context:

- In `config.toml`, uncomment `devices = ["/dev/fuse"]`.
- Give the jobs `STORAGE_DRIVER: vfs` and `STORAGE_OPTS: overlay.mount_program=/usr/bin/fuse-overlayfs`. As CI/CD variables in GitLab, they override the pipeline's own `STORAGE_DRIVER: overlay`.

These settings passed the self-test in Docker on a newer kernel. They haven't been run on a kernel older than 5.13.

## Disk

The volume in `config.toml` has a container path only, so the runner turns it into a cache volume and keeps it between jobs. It holds buildah's layer cache, which makes the next build faster.

Plan about 6 GB per concurrent job with overlay storage. That is the measured size after building k8scontainer's image, the largest one. `vfs` copies every layer in full: the same build took 14 GB.

The runner keeps a separate volume for each project and concurrent slot, and never empties it, so it grows as images change. When disk runs low, delete the volumes while no job is running; the next build then starts without a cache:

```sh
docker volume ls --filter label=com.gitlab.gitlab-runner.type=cache
docker volume rm <volume>
```
