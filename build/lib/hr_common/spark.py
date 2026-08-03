from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from hr_common.config import SilverRunConfig, is_glue_runtime, utc_now_iso


def create_spark_session(app_name: str, local: bool = True) -> SparkSession:
    builder = SparkSession.builder.appName(app_name)
    if local and not is_glue_runtime():
        builder = (
            builder.master("local[*]")
            .config("spark.driver.memory", "4g")
            .config("spark.sql.shuffle.partitions", "8")
        )
    builder = builder.config("spark.sql.adaptive.enabled", "true")
    # Partitioned overwrites replace only the partitions present in this run, so a
    # full-refresh rewrites every partition without wiping unrelated ones first.
    builder = builder.config("spark.sql.sources.partitionOverwriteMode", "dynamic")
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def add_metadata_columns(df: DataFrame, cfg: SilverRunConfig) -> DataFrame:
    return df.withColumn("processed_at", F.lit(utc_now_iso())).withColumn(
        "pipeline_version", F.lit(cfg.pipeline_version)
    )
