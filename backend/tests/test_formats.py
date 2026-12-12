import pytest

from app.formats import MAX_BYTES, decode_inspection


@pytest.mark.parametrize(("payload", "media_type"), [
    (b'{', "application/json"),
    (b'<inspection><factory>Alpha', "application/xml"),
    (b'<inspection><factory>Alpha</factory><factory>Beta</factory></inspection>', "application/xml"),
    (b'factory,factory\nAlpha,Beta\n', "text/csv"),
    (b' ' * (MAX_BYTES + 1), "application/json"),
    (b'', "text/html"),
])
def test_rejects_invalid_payloads(payload, media_type):
    with pytest.raises(ValueError):
        decode_inspection(payload, media_type)
