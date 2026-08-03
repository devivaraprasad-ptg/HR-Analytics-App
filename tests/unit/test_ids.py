from hr_common.ids import (
    adp_ordinal,
    is_wrong_source_id,
    kronos_ordinal,
    strip_hr_prefix,
)


def test_strip_hr_prefix():
    assert strip_hr_prefix("HR-E00000001") == "E00000001"
    assert strip_hr_prefix("E00000001") == "E00000001"
    assert strip_hr_prefix(None) is None


def test_kronos_ordinal():
    assert kronos_ordinal("KRN-00000000") == 0
    assert kronos_ordinal("KRN-00000041") == 41
    assert kronos_ordinal("KRN-WRONG-123") is None
    assert kronos_ordinal(None) is None


def test_adp_ordinal():
    assert adp_ordinal("ADP-00000000") == 0
    assert adp_ordinal("ADP-WRONG-999") is None
    assert adp_ordinal(None) is None


def test_wrong_source_id():
    assert is_wrong_source_id("KRN-WRONG-123456")
    assert is_wrong_source_id("ADP-WRONG-654321")
    assert not is_wrong_source_id("KRN-00000001")
