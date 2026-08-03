from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StringType

from hr_common.config import SilverRunConfig
from hr_common.ids import strip_hr_prefix
from hr_common.schema_maps import HR_BRONZE_RENAMES, HR_DIMENSION_TABLES
from hr_common.spark import add_metadata_columns
from phase2.pipeline.io.bronze_reader import read_hr_csv
from phase2.pipeline.io.silver_writer import write_dimension_table

_strip_hr_udf = F.udf(strip_hr_prefix, StringType())


def _is_id_column(col_name: str) -> bool:
    """True for employment/person identifier columns that carry the HR- prefix."""
    return "employment_id" in col_name or col_name in ("person_id", "hr_person_id")


def _conform_hr_table(df: DataFrame, table: str) -> DataFrame:
    rename_map = {bronze: canon for canon, bronze in HR_BRONZE_RENAMES.get(table, {}).items()}
    for bronze_col, canon_col in rename_map.items():
        if bronze_col in df.columns:
            df = df.withColumnRenamed(bronze_col, canon_col)

    for col_name in df.columns:
        if _is_id_column(col_name):
            df = df.withColumn(col_name, _strip_hr_udf(F.col(col_name)))

    # Kronos owns the employee<->schedule link (via time punches); the HR schedule
    # dimension is a shared pattern catalog, so drop the per-employee foreign key.
    if table == "schedule" and "employment_id" in df.columns:
        df = df.drop("employment_id")

    return df


def run_conform_dimensions(spark: SparkSession, cfg: SilverRunConfig) -> None:
    for table in HR_DIMENSION_TABLES:
        df = read_hr_csv(spark, cfg, table)
        conformed = _conform_hr_table(df, table)
        conformed = add_metadata_columns(conformed, cfg)
        write_dimension_table(conformed, cfg, table)


# payroll_summary and timecard_summary conform these two small tables inline rather
# than reading the dimensions job output. This decouples them from the dimensions job
# so they can run in parallel without racing its (overwrite) writes to Silver.
def read_conformed_pay_period(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    return _conform_hr_table(read_hr_csv(spark, cfg, "pay_period"), "pay_period")


def read_conformed_pay_element(spark: SparkSession, cfg: SilverRunConfig) -> DataFrame:
    return _conform_hr_table(read_hr_csv(spark, cfg, "pay_element"), "pay_element")
