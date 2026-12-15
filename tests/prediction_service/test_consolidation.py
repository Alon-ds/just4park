from scripts.consolidate_prediction_sources import consolidate, distribution_report


def test_consolidation_prefers_verified_source_and_keeps_source_namespace() -> None:
    rows = [
        {
            "lot_id": "tlv_42",
            "observed_at": "2026-12-01T10:00:00+00:00",
            "fetched_at": "2026-12-01T10:02:00+00:00",
            "status": "AVAILABLE",
            "source": "live",
            "source_type": "real_gis",
            "source_dataset": "csv",
        },
        {
            "lot_id": "tlv_42",
            "observed_at": "2026-12-01T10:00:00+00:00",
            "fetched_at": "2026-12-01T10:01:00+00:00",
            "status": "AVAILABLE",
            "source": "live",
            "source_dataset": "dump",
        },
    ]

    consolidated, counts = consolidate(rows)

    assert len(consolidated) == 1
    assert consolidated[0]["canonical_lot_id"] == "tlv_42"
    assert consolidated[0]["feature_eligible"] == "true"
    assert consolidated[0]["binary_target"] == "1"
    assert consolidated[0]["source_datasets"] == "csv;dump"
    assert counts["raw_rows"] == 2
    assert counts["logical_observation_identities"] == 1
    assert counts["training_eligible_records"] == 1


def test_conflicts_and_unverified_archives_are_quarantined_from_training() -> None:
    rows = [
        {
            "lot_id": "tlv_9",
            "observed_at": "2026-12-01T10:00:00+00:00",
            "fetched_at": "2026-12-01T10:01:00+00:00",
            "status": "AVAILABLE",
            "source": "live",
            "source_type": "real_gis",
            "source_dataset": "csv",
        },
        {
            "lot_id": "tlv_9",
            "observed_at": "2026-12-01T10:00:00+00:00",
            "fetched_at": "2026-12-01T10:02:00+00:00",
            "status": "FULL",
            "source": "live",
            "source_dataset": "dump",
        },
        {
            "lot_id": "tlv_10",
            "observed_at": "2026-12-01T10:00:00+00:00",
            "fetched_at": "2026-12-01T10:01:00+00:00",
            "status": "FULL",
            "source": "live",
            "source_dataset": "dump",
        },
    ]

    consolidated, counts = consolidate(rows)

    conflict = next(row for row in consolidated if row["source_lot_id"] == "tlv_9")
    archive = next(row for row in consolidated if row["source_lot_id"] == "tlv_10")
    assert conflict["status"] == "CONFLICT"
    assert conflict["training_eligible"] == "false"
    assert archive["binary_target"] == "0"
    assert archive["feature_eligible"] == "false"
    assert archive["training_eligible"] == "false"
    assert counts["conflicting_observation_identities"] == 1
    assert counts["candidate_labeled_observations"] == 1


def test_distribution_report_does_not_claim_continuous_coverage() -> None:
    rows = [
        {
            "source_lot_id": "tlv_1",
            "observed_at": "2026-12-01T10:00:00+00:00",
            "local_date": "2026-12-01",
            "local_hour": "12",
            "local_weekday": "1",
            "status": "AVAILABLE",
            "binary_target": "1",
            "feature_eligible": "true",
        }
    ]
    report = distribution_report(rows)

    assert report["missing_weekdays_monday_zero"] == [0, 2, 3, 4, 5, 6]
    assert report["availability_rate_verified_source_binary_only"] == 1
    assert report["lot_coverage"]["tlv_1"]["continuous_24_7_coverage_claimed"] is False


def test_consolidation_distinguishes_manifest_declared_from_unverified_lineage() -> None:
    base = {
        "lot_id": "tlv_21",
        "observed_at": "2026-12-01T10:00:00+00:00",
        "fetched_at": "2026-12-01T10:01:00+00:00",
        "status": "AVAILABLE",
        "source": "live",
        "source_dataset": "archive",
    }
    rows, counts = consolidate(
        [
            {**base, "source_type": "real_gis", "source_dataset": "declared_csv"},
            {**base, "lot_id": "tlv_22", "source_dataset": "dec8_dump"},
        ]
    )
    declared = next(row for row in rows if row["source_lot_id"] == "tlv_21")
    unverified = next(row for row in rows if row["source_lot_id"] == "tlv_22")
    assert declared["provenance_class"] == "manifest_declared"
    assert declared["training_eligible"] == "true"
    assert unverified["provenance_class"] == "unverified"
    assert unverified["training_eligible"] == "false"
    assert counts["provenance_manifest_declared"] == 1
    assert counts["provenance_unverified"] == 1
