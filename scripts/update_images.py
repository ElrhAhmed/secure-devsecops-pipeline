"""Refresh app/data/images.json: exact tags, digests and end-of-support dates.

Run from the repository root: python scripts/update_images.py
"""

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

OUTPUT = Path(__file__).parent.parent / "app" / "data" / "images.json"
SUITES = ("trixie", "bookworm", "bullseye", "buster")

RUNTIMES = {
    "python": ["2.7", *(f"3.{minor}" for minor in range(6, 15))],
    "node": ["8", "10", "12", "14", "16", "18", "20", "22", "24", "26"],
}
END_OF_LIFE = {"python": "python", "node": "nodejs"}
SERVICES = {
    "postgres": ("library/postgres", r"18\.\d+-trixie"),
    "mysql": ("library/mysql", r"8\.4\.\d+"),
    "redis": ("library/redis", r"8\.\d+\.\d+-trixie"),
    "nginx": ("nginxinc/nginx-unprivileged", r"1\.\d*[02468]\.\d+-trixie"),
}
MANIFEST_TYPES = (
    "application/vnd.oci.image.index.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json"
)


def fetch(url: str, method: str = "GET", **headers: str):
    request = urllib.request.Request(url, method=method, headers=headers)
    return urllib.request.urlopen(request, timeout=60)


@cache
def token(repository: str) -> str:
    url = (
        "https://auth.docker.io/token?service=registry.docker.io"
        f"&scope=repository:{repository}:pull"
    )
    with fetch(url) as response:
        return json.load(response)["token"]


def list_tags(repository: str) -> list[str]:
    url = f"https://registry-1.docker.io/v2/{repository}/tags/list"
    with fetch(url, Authorization=f"Bearer {token(repository)}") as response:
        return json.load(response)["tags"]


def pin(repository: str, tags: list[str], pattern: str) -> dict | None:
    """Return the newest tag that matches the pattern, with its digest."""
    matching = [tag for tag in tags if re.fullmatch(pattern, tag)]
    if not matching:
        return None
    tag = max(matching, key=lambda tag: [int(part) for part in re.findall(r"\d+", tag)])
    url = f"https://registry-1.docker.io/v2/{repository}/manifests/{tag}"
    headers = {
        "Authorization": f"Bearer {token(repository)}",
        "Accept": MANIFEST_TYPES,
    }
    with fetch(url, "HEAD", **headers) as response:
        digest = response.headers["Docker-Content-Digest"]
    return {"image": f"{repository.removeprefix('library/')}:{tag}", "digest": digest}


def pin_runtime(runtime: str, version: str, tags: list[str]) -> dict:
    repository = f"library/{runtime}"
    number = re.escape(version) + (r"\.\d+" if runtime == "python" else r"\.\d+\.\d+")
    for suite in SUITES:
        slim = pin(repository, tags, f"{number}-(slim-{suite}|{suite}-slim)")
        if slim:
            break
    else:
        raise SystemExit(f"No slim image found for {runtime} {version}")
    variants = {
        "slim": slim,
        "full": pin(repository, tags, number),
        "alpine": pin(repository, tags, f"{number}-alpine"),
    }
    return {
        "suite": suite,
        "variants": {name: image for name, image in variants.items() if image},
    }


def support_dates(runtime: str) -> dict[str, str]:
    url = f"https://endoflife.date/api/{END_OF_LIFE[runtime]}.json"
    with fetch(url, **{"User-Agent": "image-pins"}) as response:
        return {release["cycle"]: release["eol"] for release in json.load(response)}


def main() -> None:
    repositories = [f"library/{name}" for name in RUNTIMES]
    repositories += [repository for repository, _ in SERVICES.values()]
    with ThreadPoolExecutor(6) as pool:
        tags = dict(zip(repositories, pool.map(list_tags, repositories), strict=True))
        dates = dict(zip(RUNTIMES, pool.map(support_dates, RUNTIMES), strict=True))
        runtimes = {
            runtime: {
                version: pool.submit(
                    pin_runtime, runtime, version, tags[f"library/{runtime}"]
                )
                for version in versions
            }
            for runtime, versions in RUNTIMES.items()
        }
        services = {
            name: pool.submit(pin, repository, tags[repository], pattern)
            for name, (repository, pattern) in SERVICES.items()
        }

    catalogue = {
        "runtimes": {
            runtime: {
                version: {"supported_until": dates[runtime][version], **job.result()}
                for version, job in versions.items()
            }
            for runtime, versions in runtimes.items()
        },
        "services": {name: job.result() for name, job in services.items()},
    }
    OUTPUT.write_text(json.dumps(catalogue, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
