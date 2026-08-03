from hr_common.config import SilverRunConfig, silver_config_from_dict


def test_silver_run_config_local_paths():
    cfg = silver_config_from_dict({"scale": "pilot"})
    assert cfg.bronze_root.endswith("scale=pilot")
    assert "source_system=HR" in cfg.bronze_table_uri("HR", "employee")
    assert cfg.silver_table_uri("payroll_summary").endswith("payroll_summary")


def test_silver_run_config_s3_paths():
    cfg = SilverRunConfig(
        scale="full",
        bronze_dir="data/bronze",
        silver_dir="data/silver",
        data_lake_bucket="hr-poc-bronze-123456789",
        aws_region="us-west-2",
        bronze_prefix="bronze",
        silver_prefix="silver",
        pipeline_version="0.2.0",
        use_s3=True,
    )
    assert cfg.bronze_root == "s3://hr-poc-bronze-123456789/bronze/scale=full"
    assert cfg.silver_meta_uri("metrics.json").endswith("meta/metrics.json")
