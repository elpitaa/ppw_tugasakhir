import unittest
from unittest.mock import patch

import requests

from modules.pagerank import crawl, state


class FakeResponse:
    status_code = 200
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"{self.status_code} Client Error",
                response=self,
            )

    def iter_content(self, chunk_size):
        yield self.content

    def close(self):
        return None


class FakeSession:
    def __init__(self, with_forbidden_page=False, with_ssl_failure=False):
        self.trust_env = True
        self.with_forbidden_page = with_forbidden_page
        self.with_ssl_failure = with_ssl_failure

    def mount(self, prefix, adapter):
        return None

    def get(self, url, **kwargs):
        if url.endswith("/blocked"):
            if self.with_ssl_failure:
                raise requests.exceptions.SSLError("certificate verify failed")
            return FakeResponse(b"", status_code=403)
        if url == "https://example.com" and self.with_forbidden_page:
            content = b'<a href="/blocked">blocked</a><a href="/two">two</a>'
        elif url == "https://example.com":
            content = b'<a href="/two">two</a>'
        else:
            content = b"<p>second page</p>"
        return FakeResponse(content)

    def close(self):
        return None


class PageRankCrawlerTests(unittest.TestCase):
    def test_crawl_builds_graph_and_page_ranks_without_network_access(self):
        with patch("modules.pagerank.requests.Session", return_value=FakeSession()):
            with patch("modules.pagerank.is_public_host", return_value=True):
                with patch("modules.pagerank._allowed_by_robots", return_value=True):
                    with patch("modules.pagerank.time.sleep"):
                        crawl("https://example.com", max_depth=1, max_pages=2)

        self.assertEqual(state["pages_crawled"], 2)
        self.assertEqual(state["graph"].number_of_edges(), 1)
        self.assertEqual(len(state["pagerank"]), 2)
        self.assertFalse(state["running"])

    def test_crawl_skips_forbidden_pages_and_ranks_accessible_pages(self):
        with patch(
            "modules.pagerank.requests.Session",
            return_value=FakeSession(with_forbidden_page=True),
        ):
            with patch("modules.pagerank.is_public_host", return_value=True):
                with patch("modules.pagerank._allowed_by_robots", return_value=True):
                    with patch("modules.pagerank.time.sleep"):
                        crawl("https://example.com", max_depth=1, max_pages=3)

        self.assertEqual(state["pages_crawled"], 2)
        self.assertEqual(len(state["pagerank"]), 3)
        self.assertIsNone(state["error"])
        self.assertIn("HTTP 403", state["warnings"][0])
        self.assertFalse(state["running"])

    def test_crawl_reports_ssl_failures_as_warnings_and_continues(self):
        with patch(
            "modules.pagerank.requests.Session",
            return_value=FakeSession(
                with_forbidden_page=True,
                with_ssl_failure=True,
            ),
        ):
            with patch("modules.pagerank.is_public_host", return_value=True):
                with patch("modules.pagerank._allowed_by_robots", return_value=True):
                    with patch("modules.pagerank.time.sleep"):
                        crawl("https://example.com", max_depth=1, max_pages=3)

        self.assertEqual(state["pages_crawled"], 2)
        self.assertEqual(len(state["pagerank"]), 3)
        self.assertIn("verifikasi sertifikat SSL gagal", state["warnings"][0])
        self.assertIsNone(state["error"])
        self.assertFalse(state["running"])


if __name__ == "__main__":
    unittest.main()
