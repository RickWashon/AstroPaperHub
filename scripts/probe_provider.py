"""One live public-metadata query using runtime credentials, with no file output."""
import argparse
from pydantic import ValidationError
from astropaperhub.providers import Provider, ProviderSettings, SearchRequest, search


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=list(Provider))
    parser.add_argument("--query", default="galaxy")
    args = parser.parse_args()
    overrides = {"APH_METADATA_PROVIDER": args.provider} if args.provider else {}
    try:
        settings = ProviderSettings(**overrides)
    except ValidationError:
        raise SystemExit("Invalid provider configuration; check secret names and key format") from None
    result = search(SearchRequest(query=args.query, limit=1), settings)
    if not result.papers:
        raise RuntimeError(f"{result.provider}: probe returned no papers")
    # No headers, raw responses, result titles, or credential diagnostics in CI logs.
    print(f"{result.provider}: authenticated query completed; records={len(result.papers)}")


if __name__ == "__main__":
    main()
