def collect(first, fetch):
    """Collect items from cursor-based pages in source order."""
    items = []
    cursor = first
    seen = set()
    while cursor is not None:
        if cursor in seen:
            raise ValueError("cursor cycle")
        seen.add(cursor)
        page = fetch(cursor)
        items.extend(page["items"])
        if not page["items"]:
            break
        cursor = page["next"]
    return items
