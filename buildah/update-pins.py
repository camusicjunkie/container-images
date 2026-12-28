#!/usr/bin/env python3
"""Move every pin in the CI image's recipe to its latest stable release.

    python3 buildah/update-pins.py

A person runs it as the first step of a normal rebuild, on a machine with
Internet access and Docker or Podman, then reviews and commits the change to
buildah/Dockerfile. The pipeline never runs it.

It prints each change as old -> new. Every lookup happens before the one write,
so if any lookup fails it exits non-zero and changes nothing.

The container engine only runs the new base image's own `dnf`, which knows what
that image's Fedora release offers. Everything else is plain HTTPS.
"""
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parent / "Dockerfile"

# Pins that are a tag and digest of one image:
# version ARG, digest ARG, registry, repository, tag with {} for the version
IMAGES = (
    ("BUILDAH_VERSION", "BUILDAH_DIGEST", "quay.io", "buildah/stable", "v{}-immutable"),
    ("FLUX_OPERATOR_VERSION", "FLUX_OPERATOR_CLI_DIGEST", "ghcr.io", "controlplaneio-fluxcd/flux-operator-cli", "v{}"),
    ("TOFU_VERSION", "TOFU_DIGEST", "ghcr.io", "opentofu/opentofu", "{}-minimal"),
    ("SHELLCHECK_VERSION", "SHELLCHECK_DIGEST", "registry-1.docker.io", "koalaman/shellcheck-alpine", "v{}"),
)
FEDORA_PACKAGES = {"CURL_VERSION": "curl", "PYYAML_VERSION": "python3-pyyaml"}
TOFU_PROVIDERS = {"TOFU_KUBERNETES_VERSION": "hashicorp/kubernetes", "TOFU_HELM_VERSION": "hashicorp/helm"}
# What the flux-operator-cli image ships, read from the recipe of its release
FLUX_CLI_RECIPE = "https://raw.githubusercontent.com/controlplaneio-fluxcd/flux-operator/v{}/cmd/cli/Dockerfile"
SHIPPED_WITH_FLUX_OPERATOR = {"FLUX_VERSION": "ghcr.io/fluxcd/flux-cli", "KUBECTL_VERSION": "registry.k8s.io/kubectl"}
HADOLINT_RELEASES = "https://github.com/hadolint/hadolint/releases"
HADOLINT_ASSET = "hadolint-linux-x86_64"

STABLE = r"\d+\.\d+\.\d+"   # no suffix, so never a pre-release or development tag
MANIFEST_TYPES = ", ".join((
    "application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"))


class LookupFailed(Exception):
    pass


@contextmanager
def looking_up(what):
    """Name `what` in any failure inside: a network error, an unexpected response."""
    try:
        yield
    except LookupFailed as e:
        raise LookupFailed(f"{what}: {e}") from None
    except Exception as e:
        raise LookupFailed(f"{what}: {type(e).__name__}: {e}") from None


def fetch(url, method="GET", headers=None):
    request = urllib.request.Request(url, method=method, headers={"User-Agent": "update-pins", **(headers or {})})
    return urllib.request.urlopen(request, timeout=60)


def redirect_target(url):
    class Stop(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    try:
        with urllib.request.build_opener(Stop).open(url, timeout=60):
            raise LookupFailed(f"{url} didn't redirect")
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            raise
        return e.headers["Location"]


def newest(versions):
    """The highest X.Y.Z among `versions`; anything else is ignored."""
    stable = [v for v in versions if re.fullmatch(STABLE, v)]
    if not stable:
        raise LookupFailed("no stable version found")
    return max(stable, key=lambda v: tuple(map(int, v.split("."))))


class Repository:
    """One image repository, read anonymously through the registry API."""

    def __init__(self, registry, name):
        self.root, self.name, self.token = f"https://{registry}", name, None

    def request(self, path, method="GET", accept="application/json"):
        url = urllib.parse.urljoin(f"{self.root}/v2/{self.name}/", path)
        try:
            return fetch(url, method, self.headers(accept))
        except urllib.error.HTTPError as e:
            if e.code != 401 or self.token:
                raise
            self.token = self.log_in(e.headers["WWW-Authenticate"])
        return fetch(url, method, self.headers(accept))

    def headers(self, accept):
        return {"Accept": accept} | ({"Authorization": f"Bearer {self.token}"} if self.token else {})

    def log_in(self, challenge):
        fields = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        query = urllib.parse.urlencode({"service": fields["service"], "scope": f"repository:{self.name}:pull"})
        with fetch(f"{fields['realm']}?{query}") as r:
            answer = json.load(r)
        return answer.get("token") or answer["access_token"]

    def tags(self):
        path = "tags/list?n=1000"
        while path:
            with self.request(path) as r:
                yield from json.load(r)["tags"] or []
                following = re.search(r'<([^>]+)>;\s*rel="?next"?', r.headers.get("Link") or "")
            path = following and following[1]

    def digest(self, tag):
        with self.request(f"manifests/{tag}", "HEAD", MANIFEST_TYPES) as r:
            digest = r.headers.get("Docker-Content-Digest") or ""
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise LookupFailed(f"the registry gave no digest for {tag}")
        return digest


def image_pins():
    pins = {}
    for version_arg, digest_arg, registry, name, tag in IMAGES:
        with looking_up(version_arg):
            repository = Repository(registry, name)
            pattern = re.escape(tag).replace(re.escape("{}"), f"({STABLE})")
            version = newest(m[1] for t in repository.tags() if (m := re.fullmatch(pattern, t)))
            pins[version_arg], pins[digest_arg] = version, repository.digest(tag.format(version))
    return pins


def shipped_pins(flux_operator):
    with looking_up("flux-operator-cli's recipe"), fetch(FLUX_CLI_RECIPE.format(flux_operator)) as r:
        recipe = r.read().decode()
    pins = {}
    for arg, image in SHIPPED_WITH_FLUX_OPERATOR.items():
        found = re.search(rf"^FROM {re.escape(image)}:v({STABLE})[@\s]", recipe, re.M)
        if not found:
            raise LookupFailed(f"{arg}: flux-operator-cli {flux_operator}'s recipe names no {image} release")
        pins[arg] = found[1]
    return pins


def fedora_pins(engine, base):
    with looking_up("Fedora packages"):
        run = subprocess.run(
            [engine, "run", "--rm", base, "dnf", "--quiet", "repoquery", "--latest-limit=1", "--arch=x86_64,noarch",
             "--queryformat=%{name} %{version}\\n", *FEDORA_PACKAGES.values()],
            capture_output=True, text=True, timeout=600)
        if run.returncode:
            raise LookupFailed(run.stderr.strip() or f"{engine} exited with {run.returncode}")
        found = dict(line.split() for line in run.stdout.splitlines() if line.strip())
        missing = set(FEDORA_PACKAGES.values()) - set(found)
        if missing:
            raise LookupFailed(f"dnf found no {', '.join(sorted(missing))}")
    return {arg: found[package] for arg, package in FEDORA_PACKAGES.items()}


def provider_pins():
    pins = {}
    for arg, provider in TOFU_PROVIDERS.items():
        with looking_up(arg), fetch(f"https://registry.opentofu.org/v1/providers/{provider}/versions") as r:
            pins[arg] = newest(v["version"] for v in json.load(r)["versions"]
                               if {"os": "linux", "arch": "amd64"} in v["platforms"])
    return pins


def hadolint_pins():
    with looking_up("HADOLINT_VERSION"):
        # GitHub redirects "latest" to the newest release that isn't a pre-release.
        # That release's own address gives its version, and its checksums come from there.
        release = redirect_target(f"{HADOLINT_RELEASES}/latest/download/checksums.sha256")
        found = re.fullmatch(rf"{re.escape(HADOLINT_RELEASES)}/download/v({STABLE})/checksums\.sha256", release)
        if not found:
            raise LookupFailed(f"the latest release is at an unexpected address, {release}")
        with fetch(release) as r:
            checksum = re.search(rf"^([0-9a-f]{{64}}) [ *]{re.escape(HADOLINT_ASSET)}$", r.read().decode(), re.M)
        if not checksum:
            raise LookupFailed(f"{release} has no SHA-256 for {HADOLINT_ASSET}")
    return {"HADOLINT_VERSION": found[1], "HADOLINT_SHA256": checksum[1]}


def look_up(engine):
    pins = image_pins()
    base = f"quay.io/buildah/stable:v{pins['BUILDAH_VERSION']}-immutable@{pins['BUILDAH_DIGEST']}"
    return (pins | shipped_pins(pins["FLUX_OPERATOR_VERSION"]) | fedora_pins(engine, base)
            | provider_pins() | hadolint_pins())


def rewrite(recipe, pins):
    """The recipe with every pin set, and the changes as (ARG, old, new)."""
    stated = dict(re.findall(r"^ARG (\w+)=(\S+)$", recipe, re.M))
    if stated.keys() != pins.keys():
        odd = ", ".join(sorted(stated.keys() ^ pins.keys()))
        raise LookupFailed(f"the Dockerfile and this script don't have the same pins: {odd}")
    for arg, new in pins.items():
        recipe = re.sub(rf"^ARG {arg}=\S+$", f"ARG {arg}={new}", recipe, flags=re.M)
    return recipe, [(arg, old, pins[arg]) for arg, old in stated.items() if old != pins[arg]]


def main():
    engine = shutil.which("docker") or shutil.which("podman")
    if not engine:
        sys.exit("needs Docker or Podman, to ask the base image's dnf for package versions")
    try:
        recipe, changes = rewrite(DOCKERFILE.read_text(encoding="utf-8"), look_up(engine))
    except LookupFailed as e:
        sys.exit(f"nothing changed: {e}")
    if not changes:
        print("Every pin is current; nothing changed.")
        return
    DOCKERFILE.write_text(recipe, encoding="utf-8")
    for arg, old, new in changes:
        print(f"{arg}: {old} -> {new}")
    print("\nReview `git diff`, then commit and push. The pipeline builds and tests the new versions.")


if __name__ == "__main__":
    main()
