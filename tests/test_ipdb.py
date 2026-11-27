import ipaddress
import json
import tempfile
import unittest
from pathlib import Path

from ipdb import IPDatabase, build


class BuildDatabaseTests(unittest.TestCase):
    def test_rejects_missing_or_empty_country_code_with_source_location(self):
        invalid_rows = (
            {"network": "1.0.0.0/24"},
            {"network": "1.0.0.0/24", "country_code": None},
            {"network": "1.0.0.0/24", "country_code": "  "},
        )

        with tempfile.TemporaryDirectory() as directory:
            for index, row in enumerate(invalid_rows):
                with self.subTest(row=row):
                    source = Path(directory) / f"source-{index}.jsonl"
                    database = Path(directory) / f"database-{index}.db"
                    source.write_text(json.dumps(row) + "\n", encoding="utf-8")

                    with self.assertRaisesRegex(ValueError, rf"{source}:1: country_code"):
                        build(str(source), str(database))

                    self.assertFalse(database.exists())

    def test_preserves_country_code_for_valid_record(self):
        row = {
            "network": "1.0.0.0/24",
            "country": "Australia",
            "country_code": "AU",
            "continent": "Oceania",
            "continent_code": "OC",
        }

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.jsonl"
            database = Path(directory) / "database.db"
            source.write_text(json.dumps(row) + "\n", encoding="utf-8")
            build(str(source), str(database))

            ip_database = IPDatabase(str(database))
            try:
                record = ip_database.lookup(ipaddress.ip_address("1.0.0.1"))
            finally:
                ip_database.conn.close()

        self.assertIsNotNone(record)
        self.assertEqual(record.country_code, "AU")


if __name__ == "__main__":
    unittest.main()
