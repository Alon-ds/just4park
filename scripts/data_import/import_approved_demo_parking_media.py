"""Idempotently import the approved AI demo covers through the local marketplace API."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

APPROVED_PACKAGE = "just4park-approved-parking-media-v1"
EXPECTED_DEMO_IDS = {"DEMO-001", "DEMO-002", "DEMO-003", "DEMO-004", "DEMO-006", "DEMO-007"}


def read_manifest(media_dir: Path) -> list[dict[str, Any]]:
    """Read the manifest of the approved demo images and check it: the supported version, exactly
    the six approved demo listings, and plain file names.
    """
    manifest = json.loads((media_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        raise ValueError("Unsupported approved media manifest version")
    entries = manifest.get("images")
    if (
        not isinstance(entries, list)
        or {entry.get("demo_id") for entry in entries} != EXPECTED_DEMO_IDS
    ):
        raise ValueError("Manifest must contain exactly the six approved demo identities")
    for entry in entries:
        if Path(entry["filename"]).name != entry["filename"]:
            raise ValueError("Manifest filenames must be simple basenames")
        path = media_dir / entry["filename"]
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if digest != entry.get("sha256"):
            raise ValueError(f"SHA-256 mismatch for {entry['filename']}")
        if entry.get("generated") is not True or entry.get("illustrative_only") is not True:
            raise ValueError(
                f"Manifest must identify {entry['demo_id']} as generated and illustrative"
            )
        with Image.open(path) as image:
            if image.format != "WEBP" or (image.width, image.height) != (1440, 1080):
                raise ValueError(f"Unexpected format or dimensions for {entry['filename']}")
    return entries


async def api_json(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    token: str | None = None,
    **kwargs: Any,
) -> Any:
    """Call the local API (with an optional bearer token) and return its JSON; a failed call raises
    an error that names the request and the status.
    """
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = await client.request(method, f"/api{path}", headers=headers, **kwargs)
    if not response.is_success:
        raise RuntimeError(f"{method} {path} failed ({response.status_code}): {response.text}")
    if response.status_code == 204:
        return None
    return response.json()


async def login(client: httpx.AsyncClient, email: str) -> str:
    """Sign in as a demo host with the dev login and return the token."""
    response = await client.post(
        "/api/users/auth/dev-login", json={"email": email, "roles": ["host"]}
    )
    if not response.is_success:
        raise RuntimeError(f"Development host login failed for {email} ({response.status_code})")
    return response.json()["access_token"]


async def get_image_hash(client: httpx.AsyncClient, token: str, image: dict[str, Any]) -> str:
    """SHA-256 of an image as the marketplace serves it, used to check that it is the approved one."""
    response = await client.get(
        f"/api/marketplace{image['url']}", headers={"Authorization": f"Bearer {token}"}
    )
    if not response.is_success:
        raise RuntimeError(f"Cannot verify stored media ({response.status_code})")
    return hashlib.sha256(response.content).hexdigest()


async def import_entry(
    client: httpx.AsyncClient,
    media_dir: Path,
    entry: dict[str, Any],
    listing: dict[str, Any],
    token: str,
) -> str:
    """Attach the approved image to its demo listing and mark the listing with the import record. A
    listing that already has the approved image is left unchanged, so the import can be repeated
    safely.
    """
    demo_id = entry["demo_id"]
    listing_id = listing["id"]
    metadata = dict(listing.get("listing_metadata") or {})
    import_record = metadata.get("approved_demo_media")
    if import_record and (
        import_record.get("asset_key") == f"{APPROVED_PACKAGE}:{demo_id}"
        and import_record.get("sha256") != entry["sha256"]
    ):
        raise RuntimeError(
            f"Stored approved asset for {demo_id} has a different checksum; refusing overwrite"
        )

    images = await api_json(
        client, "GET", f"/marketplace/v1/listings/{listing_id}/images", token=token
    )
    if import_record and import_record.get("image_id") not in {image["id"] for image in images}:
        import_record = None

    matching = None
    was_uploaded = False
    for image in images:
        if await get_image_hash(client, token, image) == entry["sha256"]:
            matching = image
            break

    if matching is None:
        path = media_dir / entry["filename"]
        response = await client.post(
            f"/api/marketplace/v1/listings/{listing_id}/images",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (path.name, path.read_bytes(), "image/webp")},
        )
        if not response.is_success:
            raise RuntimeError(
                f"Image upload for {demo_id} failed ({response.status_code}): {response.text}"
            )
        matching = response.json()
        was_uploaded = True
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise RuntimeError(f"Source asset changed during import for {demo_id}")
        images = [*images, matching]

    ordered = [matching["id"], *[image["id"] for image in images if image["id"] != matching["id"]]]
    if [image["id"] for image in sorted(images, key=lambda item: item["position"])] != ordered:
        await api_json(
            client,
            "PUT",
            f"/marketplace/v1/listings/{listing_id}/images/order",
            token=token,
            json={"image_ids": ordered},
        )
    if not matching["is_cover"]:
        await api_json(
            client,
            "PUT",
            f"/marketplace/v1/listings/{listing_id}/images/{matching['id']}/cover",
            token=token,
        )

    desired_record = {
        "asset_key": f"{APPROVED_PACKAGE}:{demo_id}",
        "image_id": matching["id"],
        "filename": entry["filename"],
        "sha256": entry["sha256"],
        "alt_he": entry["alt_he"],
        "ai_generated": True,
        "illustrative_only": True,
    }
    current_listing = await api_json(
        client, "GET", f"/marketplace/v1/listings/{listing_id}", token=token
    )
    current_metadata = dict(current_listing.get("listing_metadata") or {})
    current_record = current_metadata.get("approved_demo_media")
    if current_record and (
        current_record.get("asset_key") == desired_record["asset_key"]
        and current_record.get("sha256") != desired_record["sha256"]
    ):
        raise RuntimeError(
            f"Stored approved asset for {demo_id} changed during import; refusing overwrite"
        )
    if current_metadata.get("approved_demo_media") != desired_record:
        current_metadata["approved_demo_media"] = desired_record
        await api_json(
            client,
            "PUT",
            f"/marketplace/v1/listings/{listing_id}",
            token=token,
            json={"listing_metadata": current_metadata},
        )
    return "imported" if was_uploaded else "reused"


async def run(media_dir: Path, base_url: str) -> None:
    """Log in as each demo host, find the six demo listings by their stable demo id, and import
    each approved image.
    """
    entries = read_manifest(media_dir)
    async with httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=60) as client:
        listings_by_demo: dict[str, tuple[dict[str, Any], str]] = {}
        for host_number in range(1, 5):
            token = await login(client, f"host{host_number:02d}@just4park.test")
            mine = await api_json(client, "GET", "/marketplace/v1/listings/mine", token=token)
            for listing in mine:
                metadata = listing.get("listing_metadata") or {}
                demo_id = metadata.get("demo_listing_id")
                if demo_id in EXPECTED_DEMO_IDS:
                    if demo_id in listings_by_demo:
                        raise RuntimeError(f"Duplicate owned listing for stable identity {demo_id}")
                    listings_by_demo[demo_id] = (listing, token)

        if set(listings_by_demo) != EXPECTED_DEMO_IDS:
            missing = sorted(EXPECTED_DEMO_IDS - set(listings_by_demo))
            raise RuntimeError(
                f"Could not resolve all approved demo identities to their owners: {missing}"
            )

        for entry in entries:
            listing, token = listings_by_demo[entry["demo_id"]]
            result = await import_entry(client, media_dir, entry, listing, token)
            print(f"{entry['demo_id']} {listing['id']} {result}")


def main() -> None:
    """Command-line entry: takes the media folder and the base URL of the site."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--media-dir",
        type=Path,
        default=Path.home() / "Downloads" / "just4park-demo-parking-media",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:5199")
    args = parser.parse_args()
    asyncio.run(run(args.media_dir, args.base_url))


if __name__ == "__main__":
    main()
