"""Build release notes from GitHub and verify the distributions before publication."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import tomllib
from urllib.error import HTTPError
from urllib.request import urlopen


REPO = "disnana/fasty-safety"
URL = f"https://github.com/{REPO}"


def gh(*args):
    return subprocess.check_output(["gh", *args], encoding="utf-8").strip()


def api(path):
    return json.loads(gh("api", f"repos/{REPO}/{path}"))


def pages(path):
    return json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPO}/{path}"))


def collect(base, head):
    comparison = pages(f"compare/{base}...{head}?per_page=100")
    commits = [c for page in comparison for c in page["commits"]]
    if (comparison[0]["status"] != "ahead" or len(commits) != comparison[0]["total_commits"]
            or commits[-1]["sha"] != head):
        raise ValueError("Incomplete or divergent release history")
    shas = {c["sha"] for c in commits}
    authors = {c["author"]["login"] for c in commits if c["author"]}
    pulls, issues = set(), set()
    for page in pages("pulls?state=closed&per_page=100"):
        for pr in page:
            if not pr["merged_at"] or pr["merge_commit_sha"] not in shas:
                continue
            pulls.add(pr["number"])
            if pr["user"]:
                authors.add(pr["user"]["login"])
            query = """query($number:Int!,$endCursor:String){
              repository(owner:"disnana",name:"fasty-safety"){
                pullRequest(number:$number){closingIssuesReferences(first:100,after:$endCursor){
                  nodes{url} pageInfo{hasNextPage endCursor}
                }}
              }
            }"""
            result = gh("api", "graphql", "--paginate", "--slurp", "-f", f"query={query}",
                        "-F", f"number={pr['number']}")
            for part in json.loads(result):
                refs = part["data"]["repository"]["pullRequest"]["closingIssuesReferences"]
                issues.update(node["url"] for node in refs["nodes"])
    return len(commits), sorted(authors), sorted(pulls), sorted(issues)


def verify_files(directory, version, head):
    files = sorted(directory.iterdir())
    expected = {f"fasty_safety-{version}-py3-none-any.whl", f"fasty_safety-{version}.tar.gz"}
    if {file.name for file in files} != expected:
        raise ValueError("Unexpected distribution names")
    for file in files:
        gh("attestation", "verify", str(file), "--repo", REPO, "--source-digest", head,
           "--source-ref", "refs/heads/main", "--signer-workflow", f"{REPO}/.github/workflows/ci.yml",
           "--deny-self-hosted-runners")
    hashes = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
    for attempt in range(12):
        try:
            with urlopen(f"https://pypi.org/pypi/fasty-safety/{version}/json", timeout=20) as response:
                metadata = json.load(response)
            if {f["filename"]: f["digests"]["sha256"] for f in metadata["urls"]} == hashes:
                return hashes
        except HTTPError as exc:
            if exc.code != 404:
                raise
        if attempt < 11:
            time.sleep(5)
    raise ValueError("PyPI file list or SHA-256 differs from the attested distributions")


def project_version():
    return tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]


def changelog(version):
    text = Path("CHANGELOG.md").read_text(encoding="utf-8")
    heading = f"\n## {version}\n"
    if text.count(heading) != 1:
        raise ValueError(f"Expected exactly one changelog heading for {version}")
    changes = text.split(heading, 1)[1].split("\n## ", 1)[0].strip()
    if not changes:
        raise ValueError("Empty changelog")
    return changes


def notes(version, base, head, run, hashes, history):
    count, authors, pulls, issues = history
    changes = changelog(version)
    lines = [f"## {version}", "", changes, "", "### 変更範囲 / Source range", "",
             f"- From [`{base}`]({URL}/commit/{base})",
             f"- To [`{head}`]({URL}/commit/{head})",
             f"- [{count} commits]({URL}/compare/{base}...{head}) · [CI]({URL}/actions/runs/{run})",
             "", "### 貢献者と関連項目 / Contributors and references", "",
             "ご協力ありがとうございます。Thank you to " +
             (", ".join(f"[@{name}](https://github.com/{name})" for name in authors) or "all contributors") + ".",
             "", f"- [Merged PRs]({URL}/pulls?q=is%3Apr+is%3Amerged) ({len(pulls)}) " +
             " ".join(f"[#{n}]({URL}/pull/{n})" for n in pulls),
             f"- [Issues linked for closure]({URL}/issues) ({len(issues)}) " +
             " ".join(f"[#{url.rsplit('/', 1)[1]}]({url})" for url in issues),
             "", "### 配布物 / Distributions", "",
             f"[PyPI {version}](https://pypi.org/project/fasty-safety/{version}/#files)", "",
             "```text", *(f"{digest}  {name}" for name, digest in hashes.items()), "```",
             "", "SHA-256 · GitHub build provenance", "", "```sh",
             *(f"gh attestation verify {name} --repo {REPO} --source-digest {head}" for name in hashes),
             "```"]
    return "\n".join(line.rstrip() for line in lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--head", required=True)
    parser.add_argument("--run", required=True, type=int)
    parser.add_argument("--assets", type=Path, default=Path("dist"))
    parser.add_argument("--base", help="Override previous release only for a local preview")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    version = project_version()
    tag = f"v{version}"
    if args.publish and args.base:
        parser.error("Publication uses the latest release as its base")
    base = args.base
    if not base:
        previous = api("releases/latest")
        base = api(f"commits/{previous['tag_name']}")["sha"]
        if previous["target_commitish"] != base:
            raise ValueError("Previous tag differs from its release commit")
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, args.head)):
        raise ValueError("Expected full source commit hashes")
    hashes = verify_files(args.assets, version, args.head)
    history = collect(base, args.head)
    body = notes(version, base, args.head, args.run, hashes, history)
    output = args.assets.parent / "release-body.md"
    output.write_text(body, encoding="utf-8", newline="\n")
    if not args.publish:
        return
    if any(ref["ref"] == f"refs/tags/{tag}" for ref in api(f"git/matching-refs/tags/{tag}")):
        raise ValueError("Release tag already exists")
    gh("release", "create", tag, "--draft", "--target", args.head, "--repo", REPO,
       "--title", f"fasty-safety {version}", "--notes-file", str(output),
       *(str(args.assets / name) for name in hashes))
    release = json.loads(gh("release", "view", tag, "--repo", REPO, "--json", "assets,targetCommitish,isDraft"))
    actual = {asset["name"]: asset["digest"] for asset in release["assets"]}
    if (not release["isDraft"] or release["targetCommitish"] != args.head
            or actual != {name: f"sha256:{value}" for name, value in hashes.items()}):
        raise ValueError("Draft differs from verified distributions")
    gh("release", "edit", tag, "--draft=false", "--latest", "--repo", REPO)
    if api(f"commits/{tag}")["sha"] != args.head:
        raise ValueError("Published tag differs from source")


if __name__ == "__main__":
    main()
