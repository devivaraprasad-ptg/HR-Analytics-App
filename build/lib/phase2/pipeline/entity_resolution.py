from __future__ import annotations

import json

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType, StringType
from pyspark.sql.window import Window

from hr_common.config import SilverRunConfig
from hr_common.ids import adp_ordinal, kronos_ordinal, strip_hr_prefix
from hr_common.spark import add_metadata_columns
from phase2.pipeline.io.bronze_reader import read_hr_csv, read_parquet_dataset, read_source_csv
from phase2.pipeline.io.silver_writer import write_meta_json, write_silver_table

MATCH_METHOD_SEQUENTIAL = "SEQUENTIAL_ID"
MATCH_METHOD_UNRESOLVED = "UNRESOLVED"
MATCH_CONFIDENCE_HIGH = 1.0
MATCH_CONFIDENCE_NONE = 0.0

_ORDINAL = "_ordinal"

_strip_hr_udf = F.udf(strip_hr_prefix, StringType())
_kronos_ordinal_udf = F.udf(kronos_ordinal, IntegerType())
_adp_ordinal_udf = F.udf(adp_ordinal, IntegerType())


def _match_columns(source_id_col: str, method_col: str, confidence_col: str) -> list:
    """Method/confidence for a source: SEQUENTIAL_ID when the id resolved, else UNRESOLVED."""
    resolved = F.col(source_id_col).isNotNull()
    return [
        F.when(resolved, F.lit(MATCH_METHOD_SEQUENTIAL))
        .otherwise(F.lit(MATCH_METHOD_UNRESOLVED))
        .alias(method_col),
        F.when(resolved, F.lit(MATCH_CONFIDENCE_HIGH))
        .otherwise(F.lit(MATCH_CONFIDENCE_NONE))
        .alias(confidence_col),
    ]


def build_employee_crosswalk(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    """Resolve HR employees to Kronos/ADP ids by decoding the source-id ordinal.

    Each source id encodes the employee's 0-based generation ordinal (``KRN-{i}``),
    which equals the employee's rank in ``employment_id`` order. We rank HR employees
    and left-join on that ordinal, so a resolved employee keeps its real source id and
    an unresolvable (WRONG/garbage) source id yields a null link (method=UNRESOLVED).
    This is order-independent and correct regardless of where employment numbering starts.
    """
    hr = read_hr_csv(spark, cfg, "employee")
    kronos_xref = read_source_csv(spark, cfg, "KRONOS", "employee_xref")
    adp_xref = read_source_csv(spark, cfg, "ADP", "employee_xref")

    hr = hr.withColumn("employment_id", _strip_hr_udf(F.col("hr_employment_id")))

    hr_count = hr.count()
    kronos_count = kronos_xref.count()
    adp_count = adp_xref.count()
    if hr_count != kronos_count or hr_count != adp_count:
        raise ValueError(
            f"Xref row count mismatch: HR={hr_count}, KRONOS={kronos_count}, ADP={adp_count}"
        )

    # ponytail: single-partition window over ~n employees (93K at full scale) to assign
    # the 0-based rank. Small enough to sort on one executor; upgrade path is a
    # zipWithIndex-style RDD if employee volume ever grows by orders of magnitude.
    employees = hr.select("employment_id", "hr_employment_id").withColumn(
        _ORDINAL, F.row_number().over(Window.orderBy("employment_id")) - 1
    )

    kronos = (
        kronos_xref.withColumn(_ORDINAL, _kronos_ordinal_udf(F.col("kronos_employee_id")))
        .filter(F.col(_ORDINAL).isNotNull())
        .select(_ORDINAL, "kronos_employee_id", "kronos_badge_id")
    )
    adp = (
        adp_xref.withColumn(_ORDINAL, _adp_ordinal_udf(F.col("adp_employee_id")))
        .filter(F.col(_ORDINAL).isNotNull())
        .select(_ORDINAL, "adp_employee_id", "adp_file_number")
    )

    crosswalk = employees.join(kronos, _ORDINAL, "left").join(adp, _ORDINAL, "left")

    return crosswalk.select(
        "employment_id",
        "hr_employment_id",
        "kronos_employee_id",
        "adp_employee_id",
        "kronos_badge_id",
        "adp_file_number",
        *_match_columns("kronos_employee_id", "kronos_match_method", "kronos_match_confidence"),
        *_match_columns("adp_employee_id", "adp_match_method", "adp_match_confidence"),
    ).dropDuplicates(["employment_id"])


REASON_FACT_ID_UNRESOLVED = "fact_id_not_in_crosswalk"
_FACT_ROWS = "fact_rows"


def _fact_id_counts(facts: DataFrame, source_id_col: str) -> DataFrame:
    """Single scan of a fact table -> row count per source id (small result)."""
    return facts.groupBy(source_id_col).agg(F.count(F.lit(1)).alias(_FACT_ROWS))


def _unmatched_from_counts(
    counts: DataFrame,
    crosswalk: DataFrame,
    source_id_col: str,
    source_system: str,
) -> DataFrame:
    """Per-id fact counts whose id resolves to no employment_id."""
    matched = crosswalk.select(F.col(source_id_col).alias("_matched_id")).distinct()
    return (
        counts.join(matched, F.col(source_id_col) == F.col("_matched_id"), "left_anti")
        .select(
            F.lit(source_system).alias("source_system"),
            F.col(source_id_col).alias("source_employee_id"),
            F.lit(REASON_FACT_ID_UNRESOLVED).alias("reason"),
            F.col(_FACT_ROWS).cast("long").alias("affected_fact_rows"),
        )
    )


def _sum_col(df: DataFrame, col: str) -> int:
    value = df.agg(F.sum(col)).first()[0]
    return int(value) if value is not None else 0


def run_entity_resolution(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    crosswalk = build_employee_crosswalk(spark, cfg).cache()
    duplicate_count = crosswalk.groupBy("employment_id").count().filter(F.col("count") > 1).count()
    if duplicate_count > 0:
        raise ValueError(f"Duplicate employment_id in crosswalk: {duplicate_count}")

    write_silver_table(add_metadata_columns(crosswalk, cfg), cfg, "employee_crosswalk")

    # Scan each fact table exactly once into small per-id counts, then reuse those
    # counts for the unmatched table, orphan totals, and fact totals.
    kronos_counts = _fact_id_counts(
        read_parquet_dataset(spark, cfg, "KRONOS", "time_punch"), "kronos_employee_id"
    ).cache()
    adp_counts = _fact_id_counts(
        read_parquet_dataset(spark, cfg, "ADP", "payroll_transaction"), "adp_employee_id"
    ).cache()

    k_unmatched = _unmatched_from_counts(kronos_counts, crosswalk, "kronos_employee_id", "KRONOS").cache()
    a_unmatched = _unmatched_from_counts(adp_counts, crosswalk, "adp_employee_id", "ADP").cache()
    unmatched = add_metadata_columns(k_unmatched.unionByName(a_unmatched), cfg)
    write_silver_table(unmatched, cfg, "unmatched_records")

    kronos_orphans = _sum_col(k_unmatched, "affected_fact_rows")
    adp_orphans = _sum_col(a_unmatched, "affected_fact_rows")
    k_total = max(_sum_col(kronos_counts, _FACT_ROWS), 1)
    a_total = max(_sum_col(adp_counts, _FACT_ROWS), 1)

    # Left join keeps one row per (deduplicated) HR employee, so crosswalk row count
    # equals the HR employee count without re-reading the CSV.
    crosswalk_count = crosswalk.count()
    # Unresolved = employees whose source id was a WRONG/garbage value (decoded to null).
    unresolved_kronos = crosswalk.filter(F.col("kronos_employee_id").isNull()).count()
    unresolved_adp = crosswalk.filter(F.col("adp_employee_id").isNull()).count()

    metrics = {
        "hr_employee_count": crosswalk_count,
        "crosswalk_count": crosswalk_count,
        "kronos_unresolved_ids": unresolved_kronos,
        "adp_unresolved_ids": unresolved_adp,
        "kronos_orphan_fact_rows": kronos_orphans,
        "adp_orphan_fact_rows": adp_orphans,
        "kronos_effective_match_rate": round(1 - kronos_orphans / k_total, 4),
        "adp_effective_match_rate": round(1 - adp_orphans / a_total, 4),
    }
    write_meta_json(cfg, "entity_resolution_metrics.json", json.dumps(metrics, indent=2))

    for cached in (k_unmatched, a_unmatched, kronos_counts, adp_counts):
        cached.unpersist()
    return crosswalk
