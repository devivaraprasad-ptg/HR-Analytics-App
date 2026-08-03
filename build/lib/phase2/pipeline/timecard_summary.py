from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from hr_common.config import SilverRunConfig
from hr_common.paths import silver_table_path
from hr_common.spark import add_metadata_columns
from phase2.pipeline.conform_dimensions import read_conformed_pay_period
from phase2.pipeline.io.bronze_reader import read_parquet_dataset
from phase2.pipeline.io.silver_writer import write_silver_table

DAILY_REGULAR_HOURS = 8.0


def _load_crosswalk(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    path = silver_table_path(cfg, "employee_crosswalk")
    return spark.read.parquet(str(path)).select("employment_id", "kronos_employee_id")


def _compute_daily_hours(punches: DataFrame) -> DataFrame:
    punches = punches.withColumn("punch_ts", F.to_timestamp("punch_timestamp"))
    if "punch_date" not in punches.columns:
        punches = punches.withColumn("punch_date", F.to_date("punch_ts"))
    else:
        punches = punches.withColumn("punch_date", F.to_date(F.col("punch_date")))

    exceptions = punches.groupBy("employment_id", "punch_date").agg(
        F.max(
            F.when(
                F.col("exception_code").isNotNull() & (F.col("exception_code") != ""),
                F.lit(1),
            ).otherwise(F.lit(0))
        ).alias("has_exception")
    )

    # ponytail: pairs consecutive IN->OUT within a single calendar day. Ceiling:
    # overnight shifts crossing midnight and unmatched IN/OUT punches are dropped
    # from hours (exceptions are still flagged separately). Upgrade path = stateful
    # shift-sessionization keyed on employee across the day boundary.
    window = Window.partitionBy("employment_id", "punch_date").orderBy("punch_ts")
    paired = (
        punches.withColumn("next_type", F.lead("punch_type").over(window))
        .withColumn("next_ts", F.lead("punch_ts").over(window))
        .filter((F.col("punch_type") == "IN") & (F.col("next_type") == "OUT"))
        .withColumn(
            "daily_hours",
            (F.unix_timestamp("next_ts") - F.unix_timestamp("punch_ts")) / F.lit(3600.0),
        )
    )
    hours = paired.groupBy("employment_id", "punch_date").agg(
        F.sum("daily_hours").alias("daily_hours"),
    )
    return hours.join(exceptions, ["employment_id", "punch_date"], "left").fillna({"has_exception": 0})


def _assign_pay_period(daily: DataFrame, pay_periods: DataFrame) -> DataFrame:
    periods = pay_periods.select(
        "pay_period_id",
        F.to_date("start_date").alias("period_start"),
        F.to_date("end_date").alias("period_end"),
    )
    # Range (non-equi) join has no hash/sort-merge plan; broadcast the small periods
    # table so it runs shuffle-free instead of degrading to a full sort-merge.
    return (
        daily.join(
            F.broadcast(periods),
            (daily["punch_date"] >= periods["period_start"])
            & (daily["punch_date"] <= periods["period_end"]),
            "inner",
        )
        .select(
            daily["employment_id"],
            periods["pay_period_id"],
            daily["daily_hours"],
            daily["has_exception"],
        )
    )


def run_timecard_summary(spark: SparkSession, cfg: SilverRunConfig) -> None:
    punches = read_parquet_dataset(spark, cfg, "KRONOS", "time_punch")
    crosswalk = _load_crosswalk(spark, cfg)
    pay_periods = read_conformed_pay_period(spark, cfg)

    joined = punches.join(crosswalk, "kronos_employee_id", "inner")
    joined = joined.withColumn("punch_ts", F.to_timestamp("punch_timestamp"))
    if "punch_date" in joined.columns:
        joined = joined.withColumn("punch_date", F.to_date(F.col("punch_date")))
    else:
        joined = joined.withColumn("punch_date", F.to_date("punch_ts"))
    daily = _compute_daily_hours(joined)
    period_daily = _assign_pay_period(daily, pay_periods)

    summary = period_daily.groupBy("employment_id", "pay_period_id").agg(
        F.round(F.sum("daily_hours"), 2).alias("total_hours"),
        F.round(
            F.sum(F.greatest(F.col("daily_hours") - F.lit(DAILY_REGULAR_HOURS), F.lit(0.0))),
            2,
        ).alias("overtime_hours"),
        (F.max("has_exception") > 0).alias("exception_flag"),
    )
    summary = summary.withColumn(
        "timecard_id",
        F.concat(F.lit("TC-"), F.col("employment_id"), F.lit("-"), F.col("pay_period_id")),
    )
    summary = add_metadata_columns(summary, cfg)
    write_silver_table(summary, cfg, "timecard_summary", partition_cols=["pay_period_id"])
