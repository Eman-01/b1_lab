
import urllib.request
import urllib.error
import urllib.parse
import json
import time
import argparse
import logging
import random
import os
import sys

MAX_RETRIES = 4


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Fault-tolerant telemetry API harvester"
    )
    parser.add_argument("--base-url", default="http://localhost:8088")
    parser.add_argument("--token", default="b1-token")
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--output", default="data/raw/harvested_api.json")
    parser.add_argument("--log", default="logs/harvester.log")
    return parser.parse_args()


def setup_logging(log_path):
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s: %(message)s"
    )



def fetch_page(base_url, token, page, limit):
    strict = False

    # Independent retry counters
    rate_limit_retries = 0
    server_retries = 0
    network_retries = 0

    while True:
        params = {
            "page": page,
            "limit": limit
        }

        if strict:
            params["strict"] = "1"

        url = f"{base_url}/v1/events?{urllib.parse.urlencode(params)}"

        request = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {token}"
            }
        )

        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                raw_data = response.read()

            try:
                return json.loads(raw_data.decode("utf-8"))

            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                logging.error(
                    "Invalid JSON on page %s: %s", page, error
                )

                if strict:
                    raise RuntimeError(
                        f"Invalid JSON persisted on page {page}"
                    )

                print(
                    f"Invalid JSON on page {page}; "
                    "retrying with strict=1..."
                )

                strict = True
                continue

        except urllib.error.HTTPError as error:

            if error.code == 401:
                raise PermissionError("HTTP 401: Invalid token")

            if error.code == 429:
                if rate_limit_retries >= 10:
                    raise RuntimeError(
                        f"Too many rate-limit responses on page {page}"
                    )

                retry_after = error.headers.get("Retry-After", "1")

                try:
                    delay = max(0, float(retry_after))
                except ValueError:
                    delay = 1

                rate_limit_retries += 1

                logging.warning(
                    "HTTP 429 on page %s; retry %s",
                    page, rate_limit_retries
                )

                print(
                    f"Rate limited. Waiting {delay} seconds..."
                )

                time.sleep(delay)
                continue

            if error.code == 503:
                if server_retries >= MAX_RETRIES:
                    raise RuntimeError(
                        f"HTTP 503 retries exhausted on page {page}"
                    )

                delay = (2 ** server_retries) + random.uniform(0, 1)
                server_retries += 1

                logging.warning(
                    "HTTP 503 on page %s; retry %s",
                    page, server_retries
                )

                print(
                    f"Server unavailable. Retrying in {delay:.2f}s..."
                )

                time.sleep(delay)
                continue

            raise

        except (urllib.error.URLError, TimeoutError) as error:
            if network_retries >= MAX_RETRIES:
                raise RuntimeError(
                    f"Network retries exhausted on page {page}: {error}"
                )

            delay = (2 ** network_retries) + random.uniform(0, 1)
            network_retries += 1

            logging.warning("Network error: %s", error)

            print(
                f"Network error. Retrying in {delay:.2f}s..."
            )

            time.sleep(delay)


def main():
    args = parse_arguments()
    setup_logging(args.log)

    if args.limit <= 0:
        print("Error: limit must be greater than zero")
        return 1

    print("API Harvester starting...")
    print("Server:", args.base_url)
    print("Page size:", args.limit)
    print("Output:", args.output)

    all_events = []
    page = 1

    try:
        while True:
            print(f"Fetching page {page}...")

            data = fetch_page(
                args.base_url,
                args.token,
                page,
                args.limit
            )

            if not isinstance(data, dict):
                raise ValueError("Unexpected API response format")

            events = data.get("events", [])

            if not isinstance(events, list):
                raise ValueError("'events' must be a list")

            if not events:
                print("No more events. Harvesting complete.")
                break

            all_events.extend(events)
            print(
                f"Retrieved {len(events)} events. "
                f"Total: {len(all_events)}"
            )

            page += 1

        output_dir = os.path.dirname(args.output)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        with open(args.output, "w", encoding="utf-8") as file:
            json.dump(all_events, file, indent=4)

        print(
            f"Successfully saved {len(all_events)} events to {args.output}"
        )
        logging.info("Harvest completed: %s events", len(all_events))
        return 0

    except PermissionError as error:
        print(f"Authentication failed: {error}")
        return 3

    except RuntimeError as error:
        print(f"Harvest failed: {error}")
        logging.error("%s", error)
        return 4

    except Exception as error:
        print(f"Harvest failed: {error}")
        logging.exception("Unexpected error")
        return 1


if __name__ == "__main__":
    sys.exit(main())
