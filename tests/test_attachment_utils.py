from src.utils.attachment_utils import MAX_ATTACHMENTS_PER_RESPONSE, build_attachments


def test_build_attachments_limits_total_count_after_deduplication():
    urls = [
        "https://img.example.com/1.jpg",
        "https://img.example.com/2.jpg",
        "https://img.example.com/2.jpg",
        "https://img.example.com/3.jpg",
        "https://img.example.com/4.jpg",
        "https://img.example.com/5.jpg",
        "https://img.example.com/6.jpg",
    ]

    attachments = build_attachments(urls)

    assert len(attachments) == MAX_ATTACHMENTS_PER_RESPONSE
    assert [attachment["url"] for attachment in attachments] == [
        "https://img.example.com/1.jpg",
        "https://img.example.com/2.jpg",
        "https://img.example.com/3.jpg",
        "https://img.example.com/4.jpg",
        "https://img.example.com/5.jpg",
    ]


def test_build_attachments_can_override_default_limit():
    attachments = build_attachments(
        [
            "https://img.example.com/1.jpg",
            "https://img.example.com/2.jpg",
            "https://img.example.com/3.jpg",
        ],
        max_attachments=2,
    )

    assert [attachment["url"] for attachment in attachments] == [
        "https://img.example.com/1.jpg",
        "https://img.example.com/2.jpg",
    ]
