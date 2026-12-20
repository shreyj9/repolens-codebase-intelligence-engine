from collections import defaultdict, deque


def analyze_changes(changed_files, known_files, edges):
    known = set(known_files)
    changed = set(changed_files)

    # Reverse import edges to identify potential dependent files.
    reverse = defaultdict(set)

    for source, target in edges:
        if source in known and target in known:
            reverse[target].add(source)

    recognized = changed & known
    unknown = changed - known

    # Multi-source BFS starts from every changed file.
    queue = deque(sorted(recognized))
    paths = {path: [path] for path in recognized}

    while queue:
        current = queue.popleft()

        for dependent in sorted(reverse[current]):
            if dependent not in paths:
                paths[dependent] = paths[current] + [dependent]
                queue.append(dependent)

    affected = sorted(set(paths) - changed)

    return {
        "changed_files": sorted(changed),
        "unrecognized_files": sorted(unknown),
        "affected_files": affected,
        "affected_count": len(affected),
        "explanations": [
            {
                "file": path,
                "dependency_path": paths[path],
                "distance": len(paths[path]) - 1,
            }
            for path in affected
        ],
    }
