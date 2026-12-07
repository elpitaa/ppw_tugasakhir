import hashlib
from itertools import combinations

import networkx as nx
import pandas as pd


def _node_id(reference_key):
    return hashlib.sha1(reference_key.encode("utf-8")).hexdigest()


def build_cocitation_graph(references):
    graph = nx.Graph()
    by_source = references.groupby("source_pdf", sort=False)

    for source_pdf, source_rows in by_source:
        unique_rows = source_rows.drop_duplicates("reference_key")
        keys = unique_rows["reference_key"].tolist()
        for row in unique_rows.to_dict("records"):
            key = row["reference_key"]
            if not key:
                continue
            node_id = _node_id(key)
            if graph.has_node(node_id):
                graph.nodes[node_id]["citation_count"] += 1
            else:
                graph.add_node(
                    node_id,
                    reference_key=key,
                    reference_text=row.get("reference_text", ""),
                    title=row.get("reference_title", ""),
                    authors=row.get("reference_authors", ""),
                    year=row.get("reference_year", ""),
                    doi=row.get("doi", ""),
                    citation_count=1,
                )

        node_ids = [_node_id(key) for key in keys if key]
        for left, right in combinations(sorted(set(node_ids)), 2):
            if graph.has_edge(left, right):
                graph[left][right]["weight"] += 1
            else:
                graph.add_edge(left, right, weight=1)

    return graph


def _reference_label(node):
    return node.get("title") or node.get("reference_text", "")


def graph_summary(references):
    if references.empty:
        return {
            "graph": nx.Graph(),
            "unique_references": 0,
            "pair_count": 0,
            "top_references": [],
            "top_pairs": [],
            "communities": [],
        }

    graph = build_cocitation_graph(references)
    top_references = sorted(
        graph.nodes(data=True),
        key=lambda item: (-item[1]["citation_count"], _reference_label(item[1]).casefold()),
    )[:10]
    top_pairs = sorted(
        graph.edges(data=True),
        key=lambda item: (-item[2]["weight"], item[0], item[1]),
    )[:20]

    communities = []
    if graph.number_of_edges():
        found = nx.community.louvain_communities(graph, weight="weight", seed=17)
        communities = [
            {
                "number": index + 1,
                "size": len(community),
                "label": _reference_label(graph.nodes[next(iter(community))])[:90],
            }
            for index, community in enumerate(
                sorted(found, key=lambda group: (-len(group), min(group)))
            )
        ]

    return {
        "graph": graph,
        "unique_references": graph.number_of_nodes(),
        "pair_count": graph.number_of_edges(),
        "top_references": [
            {
                "id": node_id,
                "label": _reference_label(attributes),
                "text": attributes.get("reference_text", ""),
                "authors": attributes.get("authors", ""),
                "year": attributes.get("year", ""),
                "doi": attributes.get("doi", ""),
                "count": attributes["citation_count"],
            }
            for node_id, attributes in top_references
        ],
        "top_pairs": [
            {
                "left": _reference_label(graph.nodes[left]),
                "right": _reference_label(graph.nodes[right]),
                "weight": attributes["weight"],
            }
            for left, right, attributes in top_pairs
        ],
        "communities": communities[:12],
    }


def cytoscape_elements(references, min_weight=1, max_nodes=500):
    graph = build_cocitation_graph(references)
    if graph.number_of_edges() == 0:
        return {"nodes": [], "edges": [], "unique_references": 0, "pair_count": 0}

    filtered_edges = [
        (left, right, attributes)
        for left, right, attributes in graph.edges(data=True)
        if attributes["weight"] >= min_weight
    ]
    participating_nodes = {node for left, right, _ in filtered_edges for node in (left, right)}
    ordered_nodes = sorted(
        participating_nodes,
        key=lambda node: (
            -graph.nodes[node]["citation_count"],
            _reference_label(graph.nodes[node]).casefold(),
        ),
    )[:max_nodes]
    selected = set(ordered_nodes)

    nodes = []
    for node_id in ordered_nodes:
        attributes = graph.nodes[node_id]
        nodes.append(
            {
                "data": {
                    "id": node_id,
                    "label": _reference_label(attributes)[:100],
                    "text": attributes.get("reference_text", ""),
                    "title": attributes.get("title", ""),
                    "authors": attributes.get("authors", ""),
                    "year": attributes.get("year", ""),
                    "doi": attributes.get("doi", ""),
                    "count": attributes["citation_count"],
                }
            }
        )

    edges = [
        {
            "data": {
                "id": left + "-" + right,
                "source": left,
                "target": right,
                "weight": attributes["weight"],
            }
        }
        for left, right, attributes in filtered_edges
        if left in selected and right in selected
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "unique_references": graph.number_of_nodes(),
        "pair_count": graph.number_of_edges(),
    }
