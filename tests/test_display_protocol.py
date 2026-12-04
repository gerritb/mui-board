from PIL import Image, ImageDraw

from muiboard.display import (
    HEIGHT,
    MODE_OFF,
    MODE_ON,
    MODE_REFRESH,
    WIDTH,
    display_body,
    frame,
    pack_image,
    reply_ok,
)


def test_frame_matches_known_requests():
    # byte-for-byte what the stock firmware sends
    assert frame(bytes([0x80, 0x00])) == bytes.fromhex("0003800080")  # get version
    assert frame(bytes([0x80, 0x0A])) == bytes.fromhex("0003800a8a")  # wait ready
    assert frame(bytes([0x80, 0x02])) == bytes.fromhex("0003800282")  # panel status


def test_reply_ok_with_captured_replies():
    assert reply_ok(bytes.fromhex("00038000000181"))  # version 1, from my board
    assert reply_ok(bytes.fromhex("000b8002006e001600160016000133"))  # panel status
    assert not reply_ok(bytes.fromhex("00038000000180"))  # wrong checksum
    assert not reply_ok(b"")  # timeout


def test_display_body_modes_and_clamping():
    assert display_body(MODE_ON, 2, 60) == bytes([0x00, 0x03, 2, 60, 0])
    assert display_body(MODE_REFRESH, 0, 100) == bytes([0x00, 0x03, 0, 100, 1])
    assert display_body(MODE_OFF, 9, 500) == bytes([0x00, 0x03, 4, 100, 2])


def test_display_body_rejects_unknown_mode():
    try:
        display_body(7, 0, 50)
    except ValueError:
        return
    raise AssertionError("mode 7 must be rejected")


def test_pack_image_size_and_header():
    body = pack_image(Image.new("1", (WIDTH, HEIGHT)))
    assert body[:10] == bytes([0x00, 0x02, 0, 0, 0, 0, 0, WIDTH, 0, HEIGHT])
    assert len(body) == 10 + WIDTH // 8 * HEIGHT
    assert set(body[10:]) == {0}


def test_pack_image_bit_order_msb_is_leftmost():
    img = Image.new("1", (WIDTH, HEIGHT))
    img.putpixel((0, 0), 1)  # top-left
    img.putpixel((WIDTH - 1, HEIGHT - 1), 1)  # bottom-right
    body = pack_image(img)[10:]
    assert body[0] == 0b1000_0000
    assert body[-1] == 0b0000_0001
    assert sum(bin(b).count("1") for b in body) == 2


def test_pack_image_full_frame_fits_frame_length():
    img = Image.new("1", (WIDTH, HEIGHT))
    ImageDraw.Draw(img).rectangle([0, 0, WIDTH - 1, HEIGHT - 1], fill=1)
    pkt = frame(pack_image(img))
    assert (pkt[0] << 8 | pkt[1]) == len(pkt) - 2
    assert pkt[-1] == sum(pkt[2:-1]) & 0xFF
