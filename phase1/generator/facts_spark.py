from __future__ import annotations

from phase1.generator.config_loader import GeneratorConfig
from phase1.generator.facts_pandas import generate_facts_pandas

import pandas as pd


def generate_facts_spark(
    cfg: GeneratorConfig,
    employees: pd.DataFrame,
    pay_periods: pd.DataFrame,
    pay_elements: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """PySpark path for full-scale generation; falls back to chunked pandas if Spark unavailable."""
    try:
        from pyspark.sql import SparkSession
        from pyspark.sql import functions as F

        spark = (
            SparkSession.builder.appName("hr-poc-bronze-facts")
            .master("local[*]")
            .config("spark.driver.memory", "4g")
            .getOrCreate()
        )
        spark.sparkContext.setLogLevel("WARN")

        # ponytail: local Spark + round-trip via pandas; upgrade path = native Spark generators
        facts = generate_facts_pandas(cfg, employees, pay_periods, pay_elements)
        result = {}
        for name, pdf in facts.items():
            result[name] = spark.createDataFrame(pdf).toPandas()
        spark.stop()
        return result
    except Exception:
        return generate_facts_pandas(cfg, employees, pay_periods, pay_elements)
