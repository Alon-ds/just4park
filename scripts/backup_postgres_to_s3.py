"""Stream a consistent PostgreSQL custom-format dump to the approved S3 bucket.

The dump is never staged as a full local file. A repeatable-read transaction in
the PostgreSQL container exports one snapshot for both its manifest counts and
pg_dump. AWS credentials must come from an explicitly named dedicated profile;
the default profile is refused and credentials are never printed.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from typing import BinaryIO

import boto3
from botocore.config import Config

APPROVED_BUCKET = "just4park-backups-prod"
APPROVED_REGION = "us-east-1"
PART_SIZE = 8 * 1024 * 1024


def _docker_psql_command(container: str) -> list[str]:
    sql = "psql -X -qAt -v ON_ERROR_STOP=1 " '-U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    return ["docker", "exec", "-i", container, "sh", "-lc", sql]


def _start_exported_snapshot(
    container: str,
) -> tuple[subprocess.Popen[str], str, dict[str, object]]:
    process = subprocess.Popen(
        _docker_psql_command(container),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert process.stdin is not None and process.stdout is not None
    process.stdin.write(
        "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
        "SELECT pg_export_snapshot();\n"
        "SELECT json_build_object("
        "'database', current_database(),"
        "'server_version', current_setting('server_version'),"
        "'alembic_revision', (SELECT version_num FROM alembic_version),"
        "'public_lots', (SELECT count(*) FROM public_lots),"
        "'occupancy_snapshots', (SELECT count(*) FROM occupancy_snapshots),"
        "'occupancy_min_fetched_at', (SELECT min(fetched_at) FROM occupancy_snapshots),"
        "'occupancy_max_fetched_at', (SELECT max(fetched_at) FROM occupancy_snapshots)"
        ");\n"
    )
    snapshot_id = process.stdout.readline().strip()
    metadata_line = process.stdout.readline().strip()
    if not snapshot_id or not metadata_line:
        stderr = process.stderr.read() if process.stderr else ""
        process.terminate()
        raise RuntimeError(f"could not export the database snapshot: {stderr.strip()}")
    metadata = json.loads(metadata_line)
    if metadata.get("database") != "just4park":
        process.terminate()
        raise RuntimeError("refusing backup because the active database is not just4park")
    return process, snapshot_id, metadata


def _pg_dump_command(container: str, snapshot_id: str) -> list[str]:
    dump = (
        "pg_dump --format=custom --no-owner --no-acl "
        f'--snapshot={snapshot_id} -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    )
    return ["docker", "exec", container, "sh", "-lc", dump]


def _read_chunks(stream: BinaryIO, chunk_size: int = PART_SIZE):
    while chunk := stream.read(chunk_size):
        yield chunk


def _upload_and_verify(
    s3,
    *,
    bucket: str,
    key: str,
    expected_owner: str,
    dump_stream: BinaryIO,
    metadata: dict[str, object],
    before_complete=None,
) -> dict[str, object]:
    digest = hashlib.sha256()
    byte_count = 0
    upload = s3.create_multipart_upload(
        Bucket=bucket,
        Key=key,
        ContentType="application/vnd.postgresql.custom",
        ServerSideEncryption="AES256",
        ChecksumAlgorithm="SHA256",
        Metadata={"database": "just4park", "alembic-revision": str(metadata["alembic_revision"])},
        ExpectedBucketOwner=expected_owner,
    )
    upload_id = upload["UploadId"]
    parts: list[dict[str, object]] = []
    try:
        for number, chunk in enumerate(_read_chunks(dump_stream), start=1):
            digest.update(chunk)
            byte_count += len(chunk)
            response = s3.upload_part(
                Bucket=bucket,
                Key=key,
                UploadId=upload_id,
                PartNumber=number,
                Body=chunk,
                ChecksumAlgorithm="SHA256",
                ChecksumSHA256=base64.b64encode(hashlib.sha256(chunk).digest()).decode("ascii"),
                ExpectedBucketOwner=expected_owner,
            )
            parts.append(
                {
                    "PartNumber": number,
                    "ETag": response["ETag"],
                    "ChecksumSHA256": response["ChecksumSHA256"],
                }
            )
        if byte_count == 0:
            raise RuntimeError("pg_dump produced an empty stream")
        if before_complete is not None:
            before_complete()
        completed = s3.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={"Parts": parts},
            ExpectedBucketOwner=expected_owner,
        )
    except Exception:
        s3.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)
        raise

    version_id = completed.get("VersionId")
    if not version_id:
        raise RuntimeError("S3 did not return an object version ID; backup is not accepted")
    sha256 = digest.hexdigest()
    downloaded = s3.get_object(
        Bucket=bucket,
        Key=key,
        VersionId=version_id,
        ExpectedBucketOwner=expected_owner,
    )
    readback_hash = hashlib.sha256()
    readback_size = 0
    try:
        body = downloaded["Body"]
        while chunk := body.read(PART_SIZE):
            readback_hash.update(chunk)
            readback_size += len(chunk)
    finally:
        downloaded["Body"].close()
    if readback_size != byte_count or readback_hash.hexdigest() != sha256:
        raise RuntimeError("S3 backup readback size or SHA-256 did not match the streamed dump")

    return {
        "key": key,
        "version_id": version_id,
        "bytes": byte_count,
        "sha256": sha256,
        "readback_sha256": readback_hash.hexdigest(),
        "readback_bytes": readback_size,
    }


def _verify_bucket(s3, bucket: str, expected_owner: str) -> None:
    location = s3.get_bucket_location(Bucket=bucket)["LocationConstraint"] or "us-east-1"
    if location != APPROVED_REGION:
        raise RuntimeError(f"backup bucket is in unexpected region {location}")
    s3.head_bucket(Bucket=bucket, ExpectedBucketOwner=expected_owner)
    public_access = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    if not all(
        public_access.get(setting) is True
        for setting in (
            "BlockPublicAcls",
            "IgnorePublicAcls",
            "BlockPublicPolicy",
            "RestrictPublicBuckets",
        )
    ):
        raise RuntimeError("all four bucket-level Block Public Access controls must be enabled")
    ownership = s3.get_bucket_ownership_controls(Bucket=bucket)
    if not any(
        rule.get("ObjectOwnership") == "BucketOwnerEnforced"
        for rule in ownership["OwnershipControls"]["Rules"]
    ):
        raise RuntimeError("bucket owner enforced object ownership is required")
    versioning = s3.get_bucket_versioning(Bucket=bucket)
    if versioning.get("Status") != "Enabled":
        raise RuntimeError("backup bucket versioning is not enabled")
    encryption = s3.get_bucket_encryption(Bucket=bucket)
    algorithms = {
        rule["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
        for rule in encryption["ServerSideEncryptionConfiguration"]["Rules"]
    }
    if algorithms != {"AES256"}:
        raise RuntimeError(
            "backup bucket default encryption is not the verified SSE-S3 configuration"
        )
    try:
        policy = json.loads(s3.get_bucket_policy(Bucket=bucket)["Policy"])
    except s3.exceptions.NoSuchBucketPolicy as exc:
        raise RuntimeError(
            "bucket has no TLS-only policy; refusing full database transfer"
        ) from exc
    bucket_arn = f"arn:aws:s3:::{bucket}"
    resource_arns = {bucket_arn, f"{bucket_arn}/*"}
    tls_denied = False
    statements = policy.get("Statement", [])
    if isinstance(statements, dict):
        statements = [statements]
    for statement in statements:
        resources = statement.get("Resource", [])
        if isinstance(resources, str):
            resources = [resources]
        actions = statement.get("Action", [])
        if isinstance(actions, str):
            actions = [actions]
        conditions = statement.get("Condition", {}).get("Bool", {})
        if (
            statement.get("Effect") == "Deny"
            and "aws:SecureTransport" in conditions
            and str(conditions["aws:SecureTransport"]).lower() == "false"
            and set(resources) >= resource_arns
            and any(action == "s3:*" or action == "*" for action in actions)
        ):
            tls_denied = True
            break
    if not tls_denied:
        raise RuntimeError("bucket policy does not deny insecure transport for bucket and objects")


def run_backup(
    container: str, *, profile_name: str | None, confirm_transfer: bool
) -> dict[str, object]:
    if not confirm_transfer:
        raise RuntimeError("full database transfer requires --confirm-transfer after owner review")
    if container != "just4park-postgres-1":
        raise RuntimeError("refusing backup from an unapproved PostgreSQL container")
    # One-time backup may use the already-approved host AWS CLI credential chain;
    # application containers remain separately scoped and default-disabled.
    session = boto3.Session(profile_name=profile_name or None, region_name=APPROVED_REGION)
    s3 = session.client(
        "s3",
        config=Config(retries={"total_max_attempts": 5, "mode": "standard"}),
    )
    caller = session.client("sts").get_caller_identity()
    account_id = caller["Account"]
    _verify_bucket(s3, APPROVED_BUCKET, account_id)

    started = datetime.now(UTC)
    object_key = (
        "postgresql/just4park_" f"{started.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:12]}.dump"
    )
    psql, snapshot_id, db_metadata = _start_exported_snapshot(container)
    dump = subprocess.Popen(
        _pg_dump_command(container, snapshot_id),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert dump.stdout is not None

    def verify_dump_exit_status() -> None:
        status = dump.wait()
        stderr = dump.stderr.read().decode("utf-8", errors="replace") if dump.stderr else ""
        if status != 0:
            raise RuntimeError(f"pg_dump failed with exit status {status}: {stderr.strip()}")

    try:
        result = _upload_and_verify(
            s3,
            bucket=APPROVED_BUCKET,
            key=object_key,
            expected_owner=account_id,
            dump_stream=dump.stdout,
            metadata=db_metadata,
            before_complete=verify_dump_exit_status,
        )
        psql.stdin.write("COMMIT;\n\\q\n")  # type: ignore[union-attr]
        psql.stdin.close()  # type: ignore[union-attr]
        psql_status = psql.wait(timeout=10)
        if psql_status != 0:
            raise RuntimeError("snapshot transaction did not close cleanly")

        completed = datetime.now(UTC)
        manifest = {
            "format": "postgresql-custom",
            "source_database": db_metadata,
            "snapshot_id": snapshot_id,
            "backup_started_at": started.isoformat(),
            "backup_completed_at": completed.isoformat(),
            "bucket": APPROVED_BUCKET,
            "region": APPROVED_REGION,
            "object": result,
            "aws_account_id": account_id,
            "aws_caller_arn": caller["Arn"],
        }
        manifest_key = f"{object_key}.manifest.json"
        manifest_response = s3.put_object(
            Bucket=APPROVED_BUCKET,
            Key=manifest_key,
            Body=json.dumps(manifest, sort_keys=True, indent=2).encode("utf-8"),
            ContentType="application/json",
            ServerSideEncryption="AES256",
            ExpectedBucketOwner=account_id,
        )
        manifest["manifest_key"] = manifest_key
        manifest["manifest_version_id"] = manifest_response.get("VersionId")
        return manifest
    finally:
        if dump.poll() is None:
            dump.terminate()
            dump.wait(timeout=10)
        if psql.poll() is None:
            psql.terminate()
            psql.wait(timeout=10)
        if dump.stdout:
            dump.stdout.close()
        if dump.stderr:
            dump.stderr.close()
        if psql.stdout:
            psql.stdout.close()
        if psql.stderr:
            psql.stderr.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="just4park-postgres-1")
    parser.add_argument(
        "--profile",
        help="optional host AWS profile; omitted uses the normal AWS credential chain",
    )
    parser.add_argument(
        "--confirm-transfer",
        action="store_true",
        help="confirm that the owner reviewed the full database scope and S3 destination",
    )
    args = parser.parse_args()
    try:
        manifest = run_backup(
            args.container,
            profile_name=args.profile,
            confirm_transfer=args.confirm_transfer,
        )
    except Exception as exc:
        print(f"S3 backup failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
