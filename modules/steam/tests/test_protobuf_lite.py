from app.services import protobuf_lite as pb


def test_round_trip_keeps_every_field_in_order():
    fields = [
        pb.varint(1, 300), pb.fixed64(10, 76561190000000002), pb.string(2, "héllo"),
        pb.message(15, [pb.varint(2, 1)]), pb.Field(5, pb.FIXED32, 7), pb.varint(99, 1),
    ]
    decoded = pb.decode(pb.encode(fields))
    assert [(f.number, f.wire_type) for f in decoded] == [(1, 0), (10, 1), (2, 2), (15, 2), (5, 5), (99, 0)]
    assert pb.get_int(decoded, 10) == 76561190000000002
    assert pb.get_str(decoded, 2) == "héllo"
    assert pb.get_int(pb.get_message(decoded, 15), 2) == 1
    assert pb.encode(decoded) == pb.encode(fields)


def test_negative_varint_is_ten_byte_twos_complement():
    encoded = pb.encode([pb.varint(3, -500)])
    assert len(encoded) == 11
    assert pb.decode(encoded)[0].value == (1 << 64) - 500


def test_replace_keeps_position_and_other_fields():
    fields = [pb.varint(1, 1), pb.varint(2, 2), pb.varint(2, 3), pb.varint(3, 4)]
    out = pb.replace(fields, 2, [pb.varint(2, 9)])
    assert [(f.number, f.value) for f in out] == [(1, 1), (2, 9), (3, 4)]
    assert [(f.number, f.value) for f in pb.replace(fields, 7, [pb.varint(7, 0)])][-1] == (7, 0)
