"""Word error rate, the caption accuracy measure in the product plan."""
import unicodedata

def words(text):
    text = unicodedata.normalize("NFC", text.lower())
    return "".join(c if c.isalnum() or c.isspace() or c == "'" or unicodedata.combining(c) else " "
                   for c in text).split()


def wer(reference, hypothesis):
    r, h = words(reference), words(hypothesis)
    if not r:
        raise ValueError("The reference transcript is empty.")
    row = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        prev, row[0] = row[0], i
        for j, hw in enumerate(h, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (rw != hw))
    return row[-1] / len(r)
