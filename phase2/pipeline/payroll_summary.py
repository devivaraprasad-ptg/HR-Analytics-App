from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from hr_common.config import SilverRunConfig
from hr_common.paths import silver_table_path
from hr_common.spark import add_metadata_columns
from phase2.pipeline.conform_dimensions import read_conformed_pay_element, read_conformed_pay_period
from phase2.pipeline.io.bronze_reader import read_parquet_dataset
from phase2.pipeline.io.silver_writer import write_silver_table


def _assert_amounts_parsed(enriched: DataFrame) -> None:
    unparseable = enriched.filter(F.col("amount").isNull()).count()
    if unparseable > 0:
        raise ValueError(f"{unparseable} payroll transactions have a non-numeric amount")


def _load_crosswalk(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    path = silver_table_path(cfg, "employee_crosswalk")
    return spark.read.parquet(str(path)).select(
        "employment_id", "adp_employee_id"
    )


def _adp_to_hr_period_map(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    from phase2.pipeline.io.bronze_reader import read_source_csv

    adp_pp = read_source_csv(spark, cfg, "ADP", "pay_period")
    hr_pp = read_conformed_pay_period(spark, cfg)
    # Bronze columns are all strings; parse to date so the join survives format drift
    # between the two source systems rather than relying on raw string equality.
    period_map = (
        adp_pp.select(
            F.col("adp_pay_period_id"),
            F.to_date("start_date").alias("period_start"),
        )
        .join(
            hr_pp.select("pay_period_id", F.to_date("start_date").alias("period_start")),
            "period_start",
            "inner",
        )
        .select("adp_pay_period_id", "pay_period_id")
        .dropDuplicates(["adp_pay_period_id"])
    )
    if period_map.rdd.isEmpty():
        raise ValueError(
            "ADP-to-HR pay period map is empty: no start_date overlap between "
            "ADP pay_period and conformed HR pay_period. Check date formats."
        )
    return period_map


def run_payroll_summary(spark: SparkSession, cfg: SilverRunConfig) -> None:
    txns = read_parquet_dataset(spark, cfg, "ADP", "payroll_transaction")
    crosswalk = _load_crosswalk(spark, cfg)
    period_map = _adp_to_hr_period_map(spark, cfg)
    pay_elements = read_conformed_pay_element(spark, cfg).select(
        F.col("pay_element_code").alias("pe_code"),
        F.col("category").alias("element_category"),
    )

    enriched = (
        txns
        # Fail loudly on non-numeric amounts instead of silently coercing to null.
        .withColumn("amount", F.col("amount").cast("double"))
        .join(crosswalk, "adp_employee_id", "inner")
        .join(period_map, "adp_pay_period_id", "inner")
        .join(pay_elements, F.col("adp_pay_element_code") == F.col("pe_code"), "left")
        .withColumn("element_category", F.coalesce(F.col("element_category"), F.lit("unknown")))
    ).cache()  # reused by the amount check + element + summary aggregations
    _assert_amounts_parsed(enriched)

    element_df = (
        enriched.groupBy("employment_id", "pay_period_id", "adp_pay_element_code", "element_category")
        .agg(F.round(F.sum("amount"), 2).alias("amount"))
        .withColumnRenamed("adp_pay_element_code", "pay_element_code")
    )
    element_df = add_metadata_columns(element_df, cfg)
    write_silver_table(element_df, cfg, "payroll_summary_element", partition_cols=["pay_period_id"])

    # gross_pay = sum of earning-category amounts. net_pay = sum of all amounts:
    # this is correct because deductions and taxes are stored as negative amounts
    # in Bronze (see phase1 facts generator), so summing yields take-home pay.
    summary = enriched.groupBy("employment_id", "pay_period_id").agg(
        F.round(
            F.sum(F.when(F.col("element_category") == "earning", F.col("amount")).otherwise(F.lit(0.0))),
            2,
        ).alias("gross_pay"),
        F.round(F.sum("amount"), 2).alias("net_pay"),
    )
    summary = summary.withColumn(
        "summary_id",
        F.concat(F.lit("PS-"), F.col("employment_id"), F.lit("-"), F.col("pay_period_id")),
    )
    summary = add_metadata_columns(summary, cfg)
    write_silver_table(summary, cfg, "payroll_summary", partition_cols=["pay_period_id"])
    enriched.unpersist()
