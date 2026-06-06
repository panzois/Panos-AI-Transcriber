from app.export_formats import format_srt_timestamp, segments_to_srt


def test_format_srt_timestamp():
    assert format_srt_timestamp(0) == "00:00:00,000"
    assert format_srt_timestamp(61.5) == "00:01:01,500"
    assert format_srt_timestamp(3661.25) == "01:01:01,250"


def test_segments_to_srt():
    segments = [
        {"start": 0.0, "end": 1.2, "text": "Hello"},
        {"start": 1.2, "end": 2.0, "text": "world"},
    ]
    srt = segments_to_srt(segments)
    assert "1\n00:00:00,000 --> 00:00:01,200\nHello" in srt
    assert "2\n00:00:01,200 --> 00:00:02,000\nworld" in srt


def test_segments_to_srt_with_offset():
    segments = [{"start": 0.5, "end": 1.0, "text": "Hi"}]
    srt = segments_to_srt(segments, time_offset=60.0)
    assert "00:01:00,500 --> 00:01:01,000" in srt
