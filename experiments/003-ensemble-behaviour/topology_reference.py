"""003C offline reference for six-seat routing and exact graph comparisons."""
import json
from itertools import combinations, permutations
from pathlib import Path

SEATS = tuple(range(6))
PAIRS = tuple(combinations(SEATS, 2))


def graph(edges):
    result = set()
    for a, b in edges:
        if type(a) is not int or type(b) is not int or a not in SEATS or b not in SEATS or a == b:
            raise ValueError("Invalid edge")
        result.add(tuple(sorted((a, b))))
    return frozenset(result)


def revise(edges, ballots):
    """Each seat submits desired neighbours. Missing ballots keep current links."""
    old = graph(edges)
    wants = {i: {b if a == i else a for a, b in old if i in (a, b)} for i in SEATS}
    for i, peers in ballots.items():
        if type(i) is not int or i not in SEATS:
            raise ValueError("Invalid seat")
        peers = list(peers)
        graph((i, j) for j in peers)
        wants[i] = set(peers)
    return frozenset((i, j) for i, j in PAIRS if j in wants[i] and i in wants[j])


def signature(edges):
    """Minimum adjacency mask across all seat relabellings."""
    edges = graph(edges)
    return min(sum(1 << k for k, (a, b) in enumerate(PAIRS)
                   if tuple(sorted((p[a], p[b]))) in edges)
               for p in permutations(SEATS))


def paired_agreement(final_graphs):
    """Fraction of matching unordered pairs within one task and seed block."""
    keys = [signature(g) for g in final_graphs]
    matches = [a == b for a, b in combinations(keys, 2)]
    return sum(matches) / len(matches) if matches else None


if __name__ == "__main__":
    root = Path(__file__).parent
    spec = json.loads((root / "self-organisation.json").read_text())
    refs = json.loads((root / spec["reference_file"]).read_text())
    graphs = {x["id"]: graph(x["undirected_edges"]) for x in refs["conditions"]}
    graphs["ring"] = graph(spec["ring_edges"])
    starts = [graphs[name] for name in spec["starts"]]
    assert len(set(map(signature, graphs.values()))) == 5
    assert paired_agreement(starts) == 0
    assert paired_agreement([starts[1]] * 4) == 1
    assert paired_agreement([starts[0], starts[1], starts[1], starts[2]]) == 1 / 6
    assert signature([(5, i) for i in range(5)]) == signature(graphs["hub"])
    assert revise([], {0: [1]}) == graph([])
    assert revise([], {0: [1], 1: [0]}) == graph([(0, 1)])
    assert revise([(0, 1)], {1: []}) == graph([])
    assert all(revise(g, {}) == g for g in starts)
    for invalid in [{0: [0]}, {0: [6]}, {7: []}]:
        try:
            revise([], invalid)
        except ValueError:
            continue
        raise AssertionError(invalid)
    assert len(starts) * len(spec["scenarios"]) * len(spec["fixture_seeds"]) == 32
    print("003C reference checks passed")
