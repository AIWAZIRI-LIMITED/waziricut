import unittest

from waziricut import plan, render, transcribe, wer


def say(text, start=0.0, gap=0.0):
    out, t = [], start
    for w in text.split():
        out.append({"text": w, "start": t, "end": t + 0.3})
        t += 0.35 + gap
    return out


class Planning(unittest.TestCase):
    def test_earlier_take_is_dropped(self):
        words = say("Today we are going to.") + say("Today we are going to learn Python.", 4)
        self.assertEqual([p["keep"] for p in plan.plan(words)], [False, True])

    def test_different_sentences_are_kept(self):
        words = say("Python is easy to read.") + say("It is also easy to learn.", 4)
        self.assertTrue(all(p["keep"] for p in plan.plan(words)))

    def test_cue_and_filler_are_dropped(self):
        words = say("One more time.") + say("Um.", 3) + say("Hello everyone and welcome.", 5)
        self.assertEqual([p["keep"] for p in plan.plan(words)], [False, False, True])

    def test_padding_never_reaches_a_removed_word(self):
        words = [{"text": "Hello", "start": 0.0, "end": 0.5}, {"text": "um", "start": 0.55, "end": 0.9},
                 {"text": "world.", "start": 0.95, "end": 1.4}]
        segs = plan.segments(plan.phrases(words), 2.0)
        self.assertEqual(len(segs), 2)
        self.assertLessEqual(segs[0]["end"], 0.55)
        self.assertGreaterEqual(segs[1]["start"], 0.9)

    def test_long_pause_is_cut(self):
        words = say("Hello there") + say("friends.", 5)
        self.assertEqual(len(plan.segments(plan.phrases(words), 8.0)), 2)


class Rendering(unittest.TestCase):
    def test_words_move_to_output_clock(self):
        segs = plan.segments(plan.phrases(say("Hello there") + say("friends.", 5)), 8.0)
        _, words, length = render.timeline(segs)
        self.assertLess(words[-1]["start"], 2.0)
        self.assertGreaterEqual(length, words[-1]["end"] - 0.02)

    def test_caption_groups_are_short(self):
        for g in render.caption_groups(say("one two three four five six seven eight nine")):
            self.assertLessEqual(len(g), 4)


class Other(unittest.TestCase):
    def test_tokens_join_into_words(self):
        w = transcribe.words_from_tokens([" don", "'", "t", " go", "."], [0, .1, .2, .5, .6], [.1] * 5)
        self.assertEqual([x["text"] for x in w], ["don't", "go."])

    def test_wer(self):
        self.assertEqual(wer.wer("Ina kwana", "ina kwana."), 0)
        self.assertEqual(wer.wer("a b c d", "a b x d"), 0.25)


if __name__ == "__main__":
    unittest.main()
