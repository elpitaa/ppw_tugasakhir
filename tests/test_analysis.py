import unittest

import pandas as pd

from modules.kositasi.analysis.analisis_kositasi import build_cocitation_graph, cytoscape_elements
from modules.kositasi.analysis.ekstraksi_referensi import _parse_metadata, _split_references


class CitationGraphTests(unittest.TestCase):
    def setUp(self):
        self.references = pd.DataFrame(
            [
                {"source_pdf": "article-a.pdf", "reference_key": "ref-a", "reference_text": "Reference A"},
                {"source_pdf": "article-a.pdf", "reference_key": "ref-a", "reference_text": "Reference A duplicate"},
                {"source_pdf": "article-a.pdf", "reference_key": "ref-b", "reference_text": "Reference B"},
                {"source_pdf": "article-b.pdf", "reference_key": "ref-a", "reference_text": "Reference A"},
                {"source_pdf": "article-b.pdf", "reference_key": "ref-b", "reference_text": "Reference B"},
                {"source_pdf": "article-c.pdf", "reference_key": "ref-a", "reference_text": "Reference A"},
                {"source_pdf": "article-c.pdf", "reference_key": "ref-c", "reference_text": "Reference C"},
            ]
        )

    def test_graph_counts_each_reference_once_per_source(self):
        graph = build_cocitation_graph(self.references)
        node_a = next(node for node, data in graph.nodes(data=True) if data["reference_key"] == "ref-a")
        node_b = next(node for node, data in graph.nodes(data=True) if data["reference_key"] == "ref-b")

        self.assertEqual(graph.nodes[node_a]["citation_count"], 3)
        self.assertEqual(graph[node_a][node_b]["weight"], 2)

    def test_cytoscape_filter_uses_edge_weight(self):
        result = cytoscape_elements(self.references, min_weight=2)

        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(len(result["edges"]), 1)
        self.assertEqual(result["edges"][0]["data"]["weight"], 2)


class ReferenceParsingTests(unittest.TestCase):
    def test_split_references_handles_number_on_own_line(self):
        result = _split_references(
            "[1]\nAuthor, A. (2020). A reference title. Journal.\n"
            "[2]\nAnother author. Another citation text."
        )

        self.assertEqual(len(result), 2)
        self.assertIn("A reference title", result[0])

    def test_metadata_does_not_guess_title_for_non_apa_format(self):
        title, authors, year, doi = _parse_metadata(
            "J. Yang. Research of precision agriculture. Journal, 2020, 4(4): 62-69."
        )

        self.assertEqual(title, "")
        self.assertEqual(authors, "")
        self.assertEqual(year, "2020")
        self.assertEqual(doi, "")

    def test_metadata_extracts_explicit_apa_date_and_title(self):
        title, authors, year, _ = _parse_metadata(
            "A. Author (2020). A clearly stated research title. Journal of Research."
        )

        self.assertEqual(title, "A clearly stated research title")
        self.assertEqual(authors, "A. Author")
        self.assertEqual(year, "2020")


if __name__ == "__main__":
    unittest.main()
