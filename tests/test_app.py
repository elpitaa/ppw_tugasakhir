import hashlib
import unittest

from app import app
from modules.kositasi import DATA_DIR


class IntegratedAppTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_module_pages_and_assets_use_distinct_prefixes(self):
        paths = (
            "/",
            "/pagerank/",
            "/kositasi/",
            "/kositasi/crawling",
            "/kositasi/jurnal",
            "/kositasi/referensi",
            "/kositasi/graf",
            "/kositasi/analisis",
            "/kositasi/tentang",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

        pagerank_page = self.client.get("/pagerank/").get_data(as_text=True)
        self.assertIn("/kositasi/static/css/style.css", pagerank_page)
        self.assertIn("/pagerank/static/css/pagerank.css", pagerank_page)
        self.assertIn("/kositasi/dashboard", pagerank_page)
        self.assertIn("id=\"menu-toggle\"", pagerank_page)
        kositasi_page = self.client.get("/kositasi/").get_data(as_text=True)
        self.assertIn("/kositasi/static/css/style.css", kositasi_page)
        self.assertIn("/pagerank/", kositasi_page)

    def test_api_routes_are_prefixed_and_validate_inputs(self):
        status_response = self.client.get("/pagerank/api/status")
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.get_json()["warnings"], [])
        self.assertEqual(self.client.get("/pagerank/api/graph").status_code, 200)
        self.assertEqual(self.client.get("/pagerank/api/pagerank").status_code, 200)
        response = self.client.post(
            "/pagerank/api/start_crawl",
            json={"url": "http://127.0.0.1", "max_depth": 1, "max_pages": 2},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/kositasi/api/graf?min_weight=0").status_code, 400)
        self.assertEqual(self.client.get("/kositasi/api/graf?min_weight=1").status_code, 200)

    def test_extraction_without_local_pdfs_does_not_replace_dataset_results(self):
        pdf_dir = DATA_DIR / "pdf"
        if pdf_dir.exists() and any(pdf_dir.rglob("*.pdf")):
            self.skipTest("Test requires the distribution-safe dataset without source PDFs.")
        output = DATA_DIR / "referensi_ekstraksi.csv"
        before = hashlib.sha256(output.read_bytes()).hexdigest()

        response = self.client.post("/kositasi/referensi", follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("PDF tidak disertakan", response.get_data(as_text=True))
        self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(), before)


if __name__ == "__main__":
    unittest.main()
