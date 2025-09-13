"""Analyze HAR file produced by har_capture to extract API endpoints & parameters.

사용:
  python -m naver_land.har_analyze --har offices.har --domain new.land.naver.com --print-body-limit 500

결과:
 - 고유 엔드포인트 목록
 - 쿼리 파라미터 빈도
 - 200 응답 중 JSON 샘플 일부
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from collections import Counter, defaultdict
from urllib.parse import urlparse, parse_qsl


def load_har(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def analyze(har: dict, domain: str, print_body_limit: int):
    entries = har.get("log", {}).get("entries", [])
    api_entries = []
    for e in entries:
        req = e.get("request", {})
        url = req.get("url", "")
        if domain and domain not in url:
            continue
        if "/api/" in url or any(seg in url for seg in ("articles", "office", "complex", "search")):
            api_entries.append(e)

    endpoint_counter = Counter()
    param_counter = Counter()
    endpoint_params = defaultdict(set)
    samples = []

    for e in api_entries:
        req = e.get("request", {})
        url = req.get("url", "")
        parsed = urlparse(url)
        path = parsed.path
        endpoint_counter[path] += 1
        params = dict(parse_qsl(parsed.query))
        for k in params:
            param_counter[k] += 1
            endpoint_params[path].add(k)
        # 응답 바디 일부
        res = e.get("response", {})
        status = res.get("status")
        if status == 200 and len(samples) < 5:
            content = res.get("content", {})
            text = content.get("text", "")
            if text and content.get("mimeType", "").startswith("application/json"):
                snippet = text[:print_body_limit]
                samples.append((path, snippet))

    print("=== Unique Endpoints ===")
    for path, cnt in endpoint_counter.most_common():
        params_list = ",".join(sorted(endpoint_params[path]))
        print(f"{path}  count={cnt}  params=[{params_list}]")

    print("\n=== Top Query Parameters ===")
    for k, c in param_counter.most_common():
        print(f"{k}: {c}")

    print("\n=== JSON Samples (truncated) ===")
    for path, snippet in samples:
        print(f"--- {path} ---")
        print(snippet)


def build_argparser():
    p = argparse.ArgumentParser(description="Analyze Naver Land HAR")
    p.add_argument("--har", type=Path, required=True)
    p.add_argument("--domain", type=str, default="new.land.naver.com")
    p.add_argument("--print-body-limit", type=int, default=400)
    return p


def main():
    args = build_argparser().parse_args()
    har = load_har(args.har)
    analyze(har, args.domain, args.print_body_limit)


if __name__ == "__main__":  # pragma: no cover
    main()
