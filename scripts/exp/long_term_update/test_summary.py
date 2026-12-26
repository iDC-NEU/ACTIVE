"""Test round alignment without running an experiment."""
import unittest

from summarize import parse


class SlidingResultsTest(unittest.TestCase):
    log = """Start Search( 0 iter)
10 NN accuracy: 0.99 recall: 990
Update OPS: 1.25e3
Start Search( 1 iter)
10 NN accuracy: 0.97 recall: 970
Update OPS: 1000
Start Search( 2 iter)
10 NN accuracy: 0.95 recall: 950""".splitlines()

    def test_post_update_recall(self):
        self.assertEqual(parse(self.log, 2), [(1, 1250, 0.97), (2, 1000, 0.95)])

    def test_invalid_run(self):
        for lines in (self.log[:-1], self.log + self.log[-1:],
                      self.log[:2] + ["Update OPS: nan"] + self.log[3:]):
            with self.assertRaises(ValueError):
                parse(lines, 2)


if __name__ == "__main__":
    unittest.main()
