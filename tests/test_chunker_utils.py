import pytest

from src.utils.chunker_utils import ChunkerUtils

CHUNKER = ChunkerUtils()


def test_token_counter():
    text_en = "Hello world!"
    text_vi = "Xin chào thế giới!"

    assert CHUNKER.token_counter(text_en) > 0
    assert CHUNKER.token_counter(text_vi) > 0
    assert CHUNKER.token_counter("") == 0
    assert CHUNKER.token_counter("   ") == 0


def test_split_into_paragraphs():
    text = "Paragraph 1.\n\nParagraph 2.\nParagraph 3.\n\n\nParagraph 4."
    paragraphs = CHUNKER.split_into_paragraphs(text)

    assert len(paragraphs) == 4
    assert paragraphs[0] == "Paragraph 1."
    assert paragraphs[1] == "Paragraph 2."
    assert paragraphs[2] == "Paragraph 3."
    assert paragraphs[3] == "Paragraph 4."

    text = "  First para.  \n\n   Second para. \t "
    paragraphs = CHUNKER.split_into_paragraphs(text)
    assert len(paragraphs) == 2
    assert paragraphs[0] == "First para."
    assert paragraphs[1] == "Second para."


def test_split_into_sentences():
    text = "Hello! My name is John. What is your name? e.g. I am an engineer... Wait, Mr. Smith is here."
    sentences = CHUNKER.split_into_sentences(text)

    assert sentences[0] == "Hello!"
    assert sentences[1] == "My name is John."
    assert sentences[2] == "What is your name?"
    assert sentences[3] == "e.g. I am an engineer..."
    assert sentences[4] == "Wait, Mr. Smith is here."

    text_vi = "Xin chào! Bạn thế nào rồi? Trường ĐH ABC rất tuyệt. Tôi rất thích..."
    sentences_vi = CHUNKER.split_into_sentences(text_vi)
    assert len(sentences_vi) == 4
    assert sentences_vi[0] == "Xin chào!"
    assert sentences_vi[1] == "Bạn thế nào rồi?"
    assert "Trường ĐH ABC" in sentences_vi[2]


def test_chunk_text_basic():
    text = "Một. Hai. Ba. Bốn. Năm."
    chunks = CHUNKER.chunk_text(text, chunk_size=10, chunk_overlap=3)

    for chunk in chunks:
        assert CHUNKER.token_counter(chunk) <= 10


def test_chunk_text_overlap():
    text = "Paragraph 1 is here.\n\nParagraph 2 is right next to it.\n\nParagraph 3 says hello.\n\nParagraph 4 concludes it."

    total_tokens = CHUNKER.token_counter(text)
    overlap_size = 10

    chunks = CHUNKER.chunk_text(text, chunk_size=int(total_tokens / 2), chunk_overlap=overlap_size)
    assert len(chunks) > 1

    for chunk in chunks:
        assert CHUNKER.token_counter(chunk) <= int(total_tokens / 2)


def test_chunk_text_large_paragraph():
    long_sentence = "This is a very long sentence that " + "really " * 50 + "needs to be split up into smaller parts."
    chunks = CHUNKER.chunk_text(long_sentence, chunk_size=20, chunk_overlap=5)
    assert len(chunks) > 1

    for chunk in chunks:
        assert CHUNKER.token_counter(chunk) <= 20


def test_invalid_params():
    with pytest.raises(ValueError):
        CHUNKER.chunk_text("test", chunk_size=-1, chunk_overlap=0)

    with pytest.raises(ValueError):
        CHUNKER.chunk_text("test", chunk_size=50, chunk_overlap=100)
