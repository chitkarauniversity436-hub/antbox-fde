"""Configuration validation tests comparing original vs remediated YAML files."""

from pathlib import Path

from app.config import load_all_account_configs, validate_account_config


def test_remediated_configs_pass_validation() -> None:
    cfgs = load_all_account_configs(Path("account_config"))
    assert cfgs["ALPHA"]["timezone"] == "America/Los_Angeles"
    assert cfgs["BETA"]["eligibility"]["min_sprint_score"] == 65
    assert cfgs["GAMMA"]["messages"]["reminder_template"] == "interview_reminder_v2"
    for acc, cfg in cfgs.items():
        assert validate_account_config(cfg) == [], f"Unexpected issues for {acc}"


def test_original_pack_configs_flag_known_issues() -> None:
    orig_dir = Path("data/antbox_fde_pack/account_config")
    cfgs = load_all_account_configs(orig_dir)
    assert any("timezone" in i for i in validate_account_config(cfgs["ALPHA"]))
    assert any("min_sprint_score" in i for i in validate_account_config(cfgs["BETA"]))
    assert any("reminder_template" in i for i in validate_account_config(cfgs["GAMMA"]))
