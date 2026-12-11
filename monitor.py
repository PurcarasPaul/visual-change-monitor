#!/usr/bin/env python3
"""Visual change monitor: screenshot a list of pages, compare with the last run, report what changed.

Runs the Apify actor dontknow07/website-screenshot with change detection on, waits for it, then
writes a Markdown report (GitHub step summary), sets outputs, and optionally opens one GitHub issue
listing the pages that changed. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ACTOR = "dontknow07~website-screenshot"
API = "https://api.apify.com/v2"
TERMINAL = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}


class MonitorError(Exception):
    pass


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def parse_urls(raw: str) -> list[str]:
    out, seen = [], set()
    text = "\n".join(line.split("#", 1)[0] if line.strip().startswith("#") else line
                     for line in (raw or "").splitlines())
    for part in re.split(r"[\s,]+", text):
        part = part.strip()
        if not part or part.startswith("#"):
            continue
        if not re.match(r"^https?://", part, re.I):
            part = "https://" + part
        if part not in seen:
            seen.add(part)
            out.append(part)
    return out


def store_name(raw: str) -> str:
    name = re.sub(r"[^a-z0-9-]+", "-", (raw or "").lower()).strip("-")
    return (name or "visual-change-monitor")[:60].strip("-")


def build_input(cfg: dict) -> dict:
    data = {
        "urls": cfg["urls"],
        "device": cfg["device"],
        "fullPage": cfg["full_page"],
        "format": "png",
        "compareWithPrevious": True,
        "changeThresholdPercent": cfg["threshold"],
        "monitorStoreName": cfg["store"],
        "hideCookieBanners": True,
        "blockAds": True,
    }
    if cfg.get("hide_selectors"):
        data["hideSelectors"] = [x.strip() for x in re.split(r"[\n,]+", cfg["hide_selectors"]) if x.strip()]
    if cfg.get("wait_ms") is not None:
        data["waitMs"] = cfg["wait_ms"]
    return data


def http(method: str, url: str, token: str, body: dict | None = None, timeout: int = 90) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "visual-change-monitor")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise MonitorError(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {detail}") from None


def run_actor(token: str, actor_input: dict, max_minutes: int) -> tuple[dict, list[dict]]:
    run = http("POST", f"{API}/acts/{ACTOR}/runs", token, actor_input)["data"]
    run_id = run["id"]
    print(f"Started run {run_id}: https://console.apify.com/view/runs/{run_id}")
    deadline = time.time() + max_minutes * 60
    while run["status"] not in TERMINAL:
        if time.time() > deadline:
            raise MonitorError(f"run {run_id} still {run['status']} after {max_minutes} min")
        run = http("GET", f"{API}/actor-runs/{run_id}?waitForFinish=60", token, timeout=90)["data"]
    if run["status"] != "SUCCEEDED":
        raise MonitorError(f"run {run_id} ended {run['status']}: {run.get('statusMessage') or ''}")
    items = http("GET", f"{API}/datasets/{run['defaultDatasetId']}/items?clean=true&format=json", token)
    return run, items


def summarize(items: list[dict]) -> dict:
    changed = [i for i in items if i.get("changed") is True]
    first = [i for i in items if i.get("status") == "ok" and i.get("changed") is None]
    problems = [i for i in items if i.get("status") != "ok"]
    return {"changed": changed, "first": first, "problems": problems, "total": len(items)}


def _cell(text) -> str:
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def report_markdown(items: list[dict], run: dict | None) -> str:
    s = summarize(items)
    lines = ["## Visual change monitor", ""]
    lines.append(
        f"{len(s['changed'])} changed, {len(s['first'])} first snapshot, "
        f"{len(s['problems'])} failed or blocked, {s['total']} pages."
    )
    lines += ["", "| Page | Status | Changed | Screenshot | Diff |", "|---|---|---|---|---|"]
    for i in items:
        if i.get("changed") is True:
            ch = f"**yes, {i.get('changedPercent', 0):.2f}%**"
        elif i.get("changed") is False:
            ch = f"no ({i.get('changedPercent', 0):.2f}%)"
        else:
            ch = "first run" if i.get("status") == "ok" else ""
        shot = f"[open]({i['screenshotUrl']})" if i.get("screenshotUrl") else ""
        diff = f"[diff]({i['diffUrl']})" if i.get("diffUrl") else ""
        status = i.get("status", "")
        if i.get("error"):
            status += f": {i['error'][:80]}"
        lines.append(f"| {_cell(i.get('url'))} | {_cell(status)} | {ch} | {shot} | {diff} |")
    if run:
        lines += ["", f"Apify run: https://console.apify.com/view/runs/{run['id']}"]
    return "\n".join(lines) + "\n"


def issue_body(changed: list[dict], run: dict | None) -> str:
    parts = [f"{len(changed)} page(s) changed since the last check.", ""]
    for i in changed:
        parts.append(f"### {i.get('title') or i.get('url')}")
        parts.append(f"{i.get('url')}: **{i.get('changedPercent', 0):.2f}%** of the page changed.")
        if i.get("previousTakenAt"):
            parts.append(f"Previous shot: {i['previousTakenAt']}, new shot: {i.get('takenAt', '')}.")
        parts.append("")
        if i.get("diffUrl"):
            parts.append(f"Changes in red:\n\n![diff]({i['diffUrl']})")
        links = []
        if i.get("screenshotUrl"):
            links.append(f"[new screenshot]({i['screenshotUrl']})")
        if i.get("previousScreenshotUrl"):
            links.append(f"[previous screenshot]({i['previousScreenshotUrl']})")
        if links:
            parts.append(" | ".join(links))
        parts.append("")
    if run:
        parts.append(f"Apify run: https://console.apify.com/view/runs/{run['id']}")
    parts.append("\n_Opened by [visual-change-monitor](https://github.com/PurcarasPaul/visual-change-monitor)._")
    return "\n".join(parts)


def open_issue(gh_token: str, repo: str, title: str, body: str, labels: list[str]) -> str:
    payload = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=json.dumps(payload).encode(),
        method="POST",
    )
    req.add_header("Authorization", f"Bearer {gh_token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "visual-change-monitor")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())["html_url"]
    except urllib.error.HTTPError as e:
        raise MonitorError(
            f"could not open the issue (HTTP {e.code}); give the job 'permissions: issues: write'"
        ) from None


def set_output(name: str, value: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{name}={value}\n")


def config_from_env() -> dict:
    urls = parse_urls(env("INPUT_URLS"))
    if not urls:
        raise MonitorError("no URLs: set the 'urls' input (one per line)")
    try:
        threshold = float(env("INPUT_THRESHOLD", "0.5"))
    except ValueError:
        raise MonitorError("'threshold' must be a number, e.g. 0.5") from None
    wait = env("INPUT_WAIT_MS")
    return {
        "urls": urls,
        "device": env("INPUT_DEVICE", "desktop"),
        "full_page": env("INPUT_FULL_PAGE", "true").lower() != "false",
        "threshold": threshold,
        "store": store_name(env("INPUT_STORE_NAME") or "vcm-" + env("GITHUB_REPOSITORY", "local")),
        "hide_selectors": env("INPUT_HIDE_SELECTORS"),
        "wait_ms": int(wait) if wait.isdigit() else None,
    }


def main() -> int:
    token = env("APIFY_TOKEN")
    if not token:
        print("::error::APIFY_TOKEN is empty. Add it as a repository secret and pass it as 'apify-token'.")
        return 2
    try:
        cfg = config_from_env()
        run, items = run_actor(token, build_input(cfg), int(env("INPUT_MAX_MINUTES", "30") or 30))
    except MonitorError as e:
        print(f"::error::{e}")
        return 1

    md = report_markdown(items, run)
    print(md)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(md)
    report_path = env("INPUT_REPORT_PATH", "visual-change-report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)

    s = summarize(items)
    set_output("changed-count", str(len(s["changed"])))
    set_output("failed-count", str(len(s["problems"])))
    set_output("report", report_path)

    if s["changed"] and env("INPUT_OPEN_ISSUE", "true").lower() == "true":
        title = f"Visual change: {len(s['changed'])} page(s) changed"
        body = issue_body(s["changed"], run)
        gh_token, repo = env("GITHUB_TOKEN"), env("GITHUB_REPOSITORY")
        if gh_token and repo:
            labels = [x.strip() for x in env("INPUT_ISSUE_LABELS").split(",") if x.strip()]
            try:
                print(f"Opened {open_issue(gh_token, repo, title, body, labels)}")
            except MonitorError as e:
                print(f"::warning::{e}")
        else:
            print("(no GITHUB_TOKEN / GITHUB_REPOSITORY: issue not opened)\n" + title + "\n" + body)

    if s["changed"] and env("INPUT_FAIL_ON_CHANGE", "false").lower() == "true":
        print(f"::error::{len(s['changed'])} page(s) changed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
