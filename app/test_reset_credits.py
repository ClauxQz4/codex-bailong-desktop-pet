import unittest
from unittest.mock import patch

from reset_credits import credit_view, parse_reset_credits


class ResetCreditTests(unittest.TestCase):
    def test_missing_or_invalid_count_is_distinct_from_reported_zero(self):
        for summary in (None, {}, {'availableCount': True}, {'availableCount': -1}):
            with self.subTest(summary=summary):
                parsed = parse_reset_credits({'rateLimitResetCredits': summary})
                self.assertIsNone(credit_view(parsed)['count'])
        parsed = parse_reset_credits({'rateLimitResetCredits': {'availableCount': 0}})
        self.assertEqual(credit_view(parsed)['count'], 0)

    def test_expiry_rows_keep_the_reported_total_when_incomplete(self):
        deadline = 1800000000
        available = {'id': 'a', 'status': 'available', 'expiresAt': deadline}
        rows = [available, dict(available), {'id': 'b', 'status': 'available', 'expiresAt': None},
                {'id': 'c', 'status': 'redeemed', 'expiresAt': deadline + 1}]
        parsed = parse_reset_credits({'rateLimitResetCredits': {'availableCount': 3, 'credits': rows}})
        before = credit_view(parsed, deadline - 1)
        self.assertEqual(before['count'], 3)
        self.assertEqual(before['groups'], ((deadline, 1),))
        self.assertEqual(before['non_expiring'], 1)
        self.assertEqual(before['without_expiry'], 1)
        self.assertEqual(credit_view(parsed, deadline)['count'], 2)

    def test_quota_worker_delivers_balance_and_windows_from_one_read(self):
        from pet import QuotaWorker

        response = {
            'rateLimits': {'secondary': {'usedPercent': 69, 'windowDurationMins': 10080, 'resetsAt': 1800000000}},
            'rateLimitResetCredits': {'availableCount': 1, 'credits': None},
        }
        worker = QuotaWorker()
        messages = []
        worker.resetCreditsReady.connect(lambda value: messages.append(('credits', value)))
        worker.ready.connect(lambda value: messages.append(('windows', value)))
        worker.failed.connect(lambda error: messages.append(('error', str(error))))
        with patch('pet.read_quota', return_value=response) as read:
            worker.run()
        read.assert_called_once()
        self.assertEqual([kind for kind, _ in messages], ['credits', 'windows'])
        self.assertEqual(messages[0][1]['count'], 1)
        self.assertEqual(messages[1][1][0]['remaining'], 31)


if __name__ == '__main__':
    unittest.main()
