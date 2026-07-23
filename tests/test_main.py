import pytest
from main import pack_voltage_to_bytes, pack_current_to_bytes

# Tests for voltage converter
def test_pack_voltage_normal():
    """Tests a typical, valid voltage value."""
    # 3.751V -> 3751 -> 0x0E A7
    assert pack_voltage_to_bytes(3.751) == [0x0E, 0xA7]

def test_pack_voltage_zero():
    """Tests zero conversion."""
    assert pack_voltage_to_bytes(0) == [0x00, 0x00]

def test_pack_voltage_max():
    """Tests the maximum allowed value."""
    # 65.535V -> 65535 -> 0xFF FF
    assert pack_voltage_to_bytes(65.535) == [0xFF, 0xFF]

def test_pack_voltage_overflow():
    """Tests behavior on overflow (above 65.535V)."""
    # Current implementation returns [0x00, 0x00]
    assert pack_voltage_to_bytes(65.536) == [0x00, 0x00]

def test_pack_voltage_negative():
    """Tests behavior for a negative value."""
    assert pack_voltage_to_bytes(-1.0) == [0x00, 0x00]


# Tests for current converter
def test_pack_current_charge():
    """Tests a typical charging current."""
    # 10A -> (10 * 10) + 30000 = 30100 -> 0x75 94
    assert pack_current_to_bytes(10.0) == [0x75, 0x94]

def test_pack_current_discharge():
    """Tests a typical discharging current."""
    # -15.5A -> (-15.5 * 10) + 30000 = 29845 -> 0x74 95
    assert pack_current_to_bytes(-15.5) == [0x74, 0x95]
    
def test_pack_current_zero():
    """Tests zero current (offset 30000)."""
    # 0A -> 30000 -> 0x75 30
    assert pack_current_to_bytes(0) == [0x75, 0x30]

def test_pack_current_overflow():
    """Tests behavior on overflow (high charging current)."""
    # (current * 10) + 30000 > 65535  => current > 3553.5
    # Implementation should clamp to 0xFFFF
    assert pack_current_to_bytes(4000) == [0xFF, 0xFF]

def test_pack_current_underflow():
    """Tests behavior on underflow (high discharging current)."""
    # (current * 10) + 30000 < 0 => current < -3000
    # Implementation should clamp to 0x0000
    assert pack_current_to_bytes(-3001) == [0x00, 0x00]
