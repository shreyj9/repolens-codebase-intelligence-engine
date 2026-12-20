import io
import json
import re
from urllib.request import Request, urlopen
from zipfile import ZipFile


def parse_pull_request_url(url):
    match = re.fullmatch(
        r"https://github\.com/([\w.-]+)/([\w.-]+)/pull/([1-9]\d*)/?",
        url.strip(),
    )

    if not match:
        raise ValueError("Invalid GitHub pull request URL")

    owner, repo, number = match.groups()
    return owner, repo, int(number)


def fetch_changed_files(url):
    owner, repo, number = parse_pull_request_url(url)

    files = []
    page = 1

    while True:
        endpoint = (
            f"https://api.github.com/repos/{owner}/{repo}"
            f"/pulls/{number}/files?per_page=100&page={page}"
        )

        request = Request(
            endpoint,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "RepoLens",
            },
        )

        with urlopen(request, timeout=15) as response:
            batch = json.load(response)

        for item in batch:
            files.append(item["filename"])

            if item.get("previous_filename"):
                files.append(item["previous_filename"])

        if len(files) > 300:
            raise ValueError("Pull request exceeds analysis limit")

        if len(batch) < 100:
            break

        page += 1

    return sorted(set(files))


def fetch_pull_request_metadata(url):
    owner, repo, number = parse_pull_request_url(url)

    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("Invalid repository name")

    endpoint = (
        f"https://api.github.com/repos/{owner}/{repo}"
        f"/pulls/{number}"
    )

    request = Request(
        endpoint,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "RepoLens",
        },
    )

    with urlopen(request, timeout=15) as response:
        data = json.load(response)

    sha = data["base"]["sha"]

    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid commit SHA")

    return {
        "owner": owner,
        "repository": repo,
        "number": number,
        "base_sha": sha,
        "head_sha": data["head"]["sha"],
        "title": data["title"],
        "issue_references": sorted({
            int(number)
            for number in re.findall(
                r"\b(?:closes?|closed|fix(?:es|ed)?|resolves?|resolved)\s+#(\d+)",
                data.get("body") or "",
                flags=re.IGNORECASE,
            )
        })[:20],
        "milestone": {
            "title": data["milestone"]["title"],
            "state": data["milestone"]["state"],
        } if data.get("milestone") else None,
    }


def download_repository(owner, repo, sha):
    if not re.fullmatch(r"[\w.-]+", owner):
        raise ValueError("Invalid owner")

    if not re.fullmatch(r"[\w.-]+", repo):
        raise ValueError("Invalid repository")

    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("Invalid repository name")

    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid commit SHA")

    url = (
        f"https://api.github.com/repos/{owner}/{repo}"
        f"/zipball/{sha}"
    )

    request = Request(
        url,
        headers={"User-Agent": "RepoLens"},
    )

    limit = 25 * 1024 * 1024

    with urlopen(request, timeout=30) as response:
        content = response.read(limit + 1)

    if len(content) > limit:
        raise ValueError("Repository archive is too large")

    archive = io.BytesIO(content)

    with ZipFile(archive) as zipped:
        entries = zipped.infolist()

        if len(entries) > 10000:
            raise ValueError("Too many repository files")

        if sum(e.file_size for e in entries) > 100 * 1024 * 1024:
            raise ValueError("Expanded repository is too large")

    archive.seek(0)
    return archive
