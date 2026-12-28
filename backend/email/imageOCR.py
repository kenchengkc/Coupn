from functools import cache


@cache
def _reader():
    import easyocr

    return easyocr.Reader(["en"])


def classify_words(image_path):
    """Keep the first OCR sentence for the promotion extraction prompt."""
    results = _reader().readtext(image_path)
    full_text = " ".join(text for _, text, _ in results)
    return full_text.partition(".")[0] + "."
