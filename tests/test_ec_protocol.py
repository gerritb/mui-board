import pytest

from muiboard.ec import parse_power_setting, parse_status, reply_ok, request


def test_request_matches_stock_firmware():
    assert request([0x00]) == bytes.fromhex("8101007d")  # status
    assert request([0xF0, 0x00]) == bytes.fromhex("8102f0008c")  # FRAM read, power setting


@pytest.mark.parametrize("cmd", [0x80, 0x81])
def test_power_off_and_reset_are_refused(cmd):
    with pytest.raises(ValueError):
        request([cmd])


def test_parse_status_from_my_board():
    s = parse_status(bytes.fromhex("820301070171"))
    assert s.power_good and s.version == 1
    assert not s.int_switch_pressed and not s.power_switch_pressed


def test_parse_status_button_pressed():
    raw = bytearray.fromhex("8203010601")  # bit0 cleared -> INT switch pressed
    raw.append((sum(raw) & 0xFF) ^ 0xFF)
    assert parse_status(bytes(raw)).int_switch_pressed


def test_parse_power_setting_from_my_board():
    assert parse_power_setting(bytes.fromhex("8204f100860002")) == {
        "raw": 0x86,
        "autorun": True,
        "power_recovery": True,
    }


def test_reply_ok_rejects_garbage():
    assert not reply_ok(bytes.fromhex("820301070170"))
    assert not reply_ok(bytes.fromhex("00"))
    with pytest.raises(ValueError):
        parse_status(bytes.fromhex("8204f100860002"))  # valid frame, wrong type
