import unittest
from foundation.credwatch import probe

class TestCredwatchRenewal(unittest.TestCase):
    def test_renewal_probe(self):
        cred = {}
        result = probe(cred)
        self.assertEqual(result['status'], 'unbound')
        self.assertEqual(result['message'], 'Credential kind is missing')

if __name__ == '__main__':
    unittest.main()
