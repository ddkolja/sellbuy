import tempfile
import unittest
from pathlib import Path

from shared_requests import SharedRequests


class SharedRequestTests(unittest.TestCase):
    def test_answer_is_shared_persistent_and_claimed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "requests.sqlite3")
            first = SharedRequests(path)
            first.create("REQ1", 100, "iPhone 17 Pro Max 256GB Blue SIM + eSIM")
            first.add_delivery("REQ1", 200, 11)
            first.add_delivery("REQ1", 300, 12)
            self.assertEqual(set(first.deliveries("REQ1")), {(200, 11), (300, 12)})
            self.assertTrue(first.claim("REQ1", 200))
            second = SharedRequests(path)
            self.assertFalse(second.claim("REQ1", 300))
            first.complete("REQ1", "Паша", "Цена 100 000 ₽, наличие подтверждено")
            record = second.get("REQ1")
            self.assertEqual(record["status"], "answered")
            self.assertEqual(record["responder_name"], "Паша")
            self.assertEqual(record["answer"], "Цена 100 000 ₽, наличие подтверждено")
            self.assertFalse(second.claim("REQ1", 300))

    def test_uncertain_delivery_cannot_be_sent_again(self):
        with tempfile.TemporaryDirectory() as directory:
            requests = SharedRequests(str(Path(directory) / "requests.sqlite3"))
            requests.create("REQ2", 101, "AirPods Pro 3 White")
            self.assertTrue(requests.claim("REQ2", 200))
            requests.uncertain("REQ2")
            self.assertFalse(requests.claim("REQ2", 300))


if __name__ == "__main__":
    unittest.main()
