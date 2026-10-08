"""CLI: publish a results file to the private review dashboard.

    python scripts/publish_results.py --results data/results/sepsis_br.jsonl
    python scripts/publish_results.py --results data/results/demo.jsonl --name synthetic

Builds the bundle the dashboard reads (`build_bundle` in
scripts/export_demo_data.py) and uploads it to the private `results` bucket in
Supabase Storage, where only a signed-in user can read it. Uploading a set with
an existing name replaces it.

SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY come from the environment or the
root .env (gitignored). The service-role key bypasses row-level security, so it
lives only on this machine: it goes out only as a request header over https,
and is never printed.

Only synthetic and Brazilian sepsis results may leave this machine this way.
The agreements for n2c2, Indiana and MIMIC, and HIPAA for client data, do not
allow storing them with a third party, so those stamps are refused before
anything is sent.

Where this fits: after `run_pipeline.py`. It builds the bundle with
`export_demo_data.build_bundle()` and uploads it; `frontend/src/Dashboard.jsx`
downloads it for a signed-in user. On hold until the Supabase project exists.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.export_demo_data import build_bundle  # noqa: E402
from sihha.config import get_settings  # noqa: E402

BUCKET = "results"
# The sources allowed off this machine, and how the dashboard names each.
ALLOWED = {
    "synthetic": "synthetic notes",
    "sepsis_br": "Brazilian sepsis discharge summaries (anonymised, CC0)",
}
# A set name becomes a path in the bucket: letters, digits, _ and - only.
_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ENV_FILE: str | None = ".env"


class _Supabase(BaseSettings):
    """The Supabase URL and service-role key, from the environment or the root .env."""

    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    supabase_url: str | None = None
    supabase_service_role_key: SecretStr | None = None


def _client() -> httpx.Client:
    """The HTTP client for the upload; tests replace it with a fake."""
    return httpx.Client(timeout=120.0)


def main() -> int:
    """Check a results file may leave this machine, then upload it as a named set."""
    # Step 1: read the options and the results file.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--name", default=None, help="set name; defaults to the data source")
    parser.add_argument("--data", type=Path, default=Path("data/diabetic_data.csv"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--examples", type=int, default=10)
    parser.add_argument("--model", default="MedGemma 1.5 4B (Q8)")
    args = parser.parse_args()

    for path in (args.results, args.data):
        if not path.exists():
            print(f"not found: {path}", file=sys.stderr)
            return 2
    documents = [json.loads(line) for line in args.results.read_text(encoding="utf-8").splitlines()]
    if not documents:
        print(f"no documents in {args.results}")
        return 2

    # Step 2: refuse restricted or mixed data.
    # The stamp run_pipeline.py writes decides what may leave. Records from
    # before the stamp existed count as whatever this shell says.
    shell = get_settings().data_source.value
    sources = set()
    for document in documents:
        source = document.get("data_source", shell)
        if source not in ALLOWED:
            print(f"refusing to publish: {document['document_id']} is {source} data, which may "
                  "not be stored with a third party")
            return 2
        sources.add(source)
    if len(sources) > 1:
        print(f"refusing to publish: {args.results} mixes {sorted(sources)}; "
              "publish one source per set")
        return 2
    (source,) = sources

    # Step 3: check the set name and the Supabase settings.
    name = args.name if args.name is not None else source
    if not _NAME.fullmatch(name):
        print(f"refusing to publish: set name {name!r} may use letters, digits, _ and - only")
        return 2

    supabase = _Supabase(_env_file=_ENV_FILE)
    url = (supabase.supabase_url or "").rstrip("/")
    key = supabase.supabase_service_role_key
    if not url or key is None:
        print("set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (root .env) to publish")
        return 2
    if not url.startswith("https://"):
        print("refusing to publish: SUPABASE_URL must use https, "
              "since the service key travels with it")
        return 2

    # Step 4: build the bundle and upload it, replacing any set with this name.
    bundle = build_bundle(
        documents, args.data, corpus=f"{len(documents)} {ALLOWED[source]}",
        model=args.model, seed=args.seed, examples=args.examples,
    )
    body = json.dumps(bundle).encode("utf-8")
    secret = key.get_secret_value()
    with _client() as client:
        response = client.post(
            f"{url}/storage/v1/object/{BUCKET}/{name}.json",
            content=body,
            headers={
                "Authorization": f"Bearer {secret}",
                "apikey": secret,
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
        )
    if response.is_error:
        # The body is not shown: an error page could echo a header back.
        print(f"upload failed: HTTP {response.status_code}")
        return 1
    print(f"published {name}.json: {len(documents)} documents, {len(body) / 1024:.0f} KB, "
          f"to the private {BUCKET} bucket")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
