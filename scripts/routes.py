"""Resolve directly named Ren'Py transitions against all accessible script labels."""
from collections import defaultdict


def trace_named_flow(scripts):
    labels = defaultdict(list)
    for script in scripts.values():
        for entry in script["labels"]:
            labels[entry["name"]].append(entry["source"])
    option_edges = {
        (effect["source"]["file"], effect["source"]["line"])
        for script in scripts.values() for choice in script["choices"]
        for option in choice["options"] for effect in option["effects"] if "source" in effect
    }
    edges = [{**edge, "choiceId": None, "optionId": None}
             for script in scripts.values() for edge in script["flow"]
             if (edge["source"]["file"], edge["source"]["line"]) not in option_edges]
    for script in scripts.values():
        for choice in script["choices"]:
            for option in choice["options"]:
                for effect in option["effects"]:
                    if effect["type"] in {"jump", "call"}:
                        edges.append({**effect, "source": effect.get("source", option["source"]),
                                      "availability": option["availability"], "choiceId": choice["id"],
                                      "optionId": option["id"]})
    results = []
    for edge in edges:
        target = edge["target"]
        if target.startswith(".") and edge["source"]["label"]:
            target = edge["source"]["label"].split(".", 1)[0] + target
        found = labels[target]
        results.append({**edge, "target": target, "destination": found[0] if len(found) == 1 else None})
    return results
