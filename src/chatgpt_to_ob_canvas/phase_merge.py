from .model import Root


def _starting_ids(root):
    return {next(child.member_ids()) for child in root.children}


def _combine(*trees):
    """Copy matched siblings together, retaining every source's member order."""
    sources = frozenset(source for tree in trees for source in tree.conversation_ids)
    root = Root(sources)
    pending = [(root, trees)]
    while pending:
        destination, parents = pending.pop()
        by_member = {}
        groups = []
        for parent in parents:
            for child in parent.children:
                keys = [(child.kind, mid) for mid in child.member_ids()]
                group = next((by_member[key] for key in keys if key in by_member), None)
                if group is None:
                    group = []
                    groups.append(group)
                group.append(child)
                for key in keys:
                    by_member[key] = group
        for group in groups:
            messages = {source: ids.copy() for child in group for source, ids in child.messages.items()}
            merged = type(group[0])(messages=messages)
            destination.children.append(merged)
            pending.append((merged, group))
    return root


def merge_tree(tree1, tree2):
    if _starting_ids(tree1).isdisjoint(_starting_ids(tree2)):
        return None
    return _combine(tree1, tree2)


def merge(local_roots):
    roots = []
    for tree in local_roots:
        current = tree
        remaining = []
        for existing in roots:
            combined = merge_tree(current, existing)
            if combined is None:
                remaining.append(existing)
            else:
                current = combined
        remaining.append(_combine(tree) if current is tree else current)
        roots = remaining
    return sorted(roots, key=lambda root: min(root.conversation_ids))
