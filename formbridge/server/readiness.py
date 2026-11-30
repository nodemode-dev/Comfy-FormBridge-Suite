import os
import re

from .common import BridgeError


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def node_classes():
    try:
        import nodes
        return nodes.NODE_CLASS_MAPPINGS
    except Exception:
        return {}


PACK_CLASSES = {
    "ltxvideo": ("LTXVBaseSampler", "LTXVInContextSampler", "LTXVApplySTG", "LTXVExtendSampler"),
}


def pack_present(name):
    wanted = PACK_CLASSES.get(_norm(name))
    if not wanted:
        return False
    classes = node_classes()
    return all(c in classes for c in wanted)


def place_for(folder):
    try:
        import folder_paths
        paths = folder_paths.get_folder_paths(folder)
    except Exception:
        paths = []
    return "%s: %s" % (folder, paths[0] if paths else "")


def model_status(folder, file):
    present = False
    try:
        import folder_paths
        names = folder_paths.get_filename_list(folder)
        want = str(file).replace("\\", "/")
        present = any(n.replace("\\", "/") == want for n in names)
    except Exception:
        present = False
    return present


def model_identity(folder, file):
    try:
        import folder_paths
        path = folder_paths.get_full_path(folder, file)
        if path and os.path.isfile(path):
            st = os.stat(path)
            return [folder, file, st.st_size, int(st.st_mtime)]
    except Exception:
        pass
    return [folder, file, None, None]


def check_models(models):
    out = []
    for m in models:
        if not isinstance(m, dict) or not m.get("folder") or not m.get("file"):
            raise BridgeError("bad_request", "Each model needs a folder and a file.")
        out.append({
            "folder": m["folder"],
            "file": m["file"],
            "role": m.get("role", ""),
            "present": model_status(m["folder"], m["file"]),
            "size_mb": m.get("size_mb"),
            "gated": bool(m.get("gated", False)),
            "source": m.get("source", ""),
            "place": place_for(m["folder"]),
        })
    return out


def _graph_values(graph):
    values = set()
    for node in graph.values():
        for v in (node.get("inputs") or {}).values():
            if isinstance(v, str):
                values.add(v.replace("\\", "/"))
    return values


def check_workflow(wf, graph=None):
    needs = wf.get("needs", {}) or {}
    classes = node_classes()
    wanted_models = needs.get("models", [])
    if graph is None:
        used = set(needs.get("nodes", []))
        source = wf.get("graph") or {}
    else:
        used = set()
        source = graph
        values = _graph_values(graph)
        wanted_models = [m for m in wanted_models if str(m.get("file", "")).replace("\\", "/") in values]
    for node in source.values():
        if isinstance(node, dict) and node.get("class_type"):
            used.add(node["class_type"])
    node_list = [{"class": c, "present": c in classes} for c in sorted(used)]
    packs = [{"name": p, "present": pack_present(p)} for p in needs.get("packs", [])]
    models = check_models(wanted_models)
    ready = all(n["present"] for n in node_list) and all(p["present"] for p in packs) and all(m["present"] for m in models)
    return {"workflow": wf.get("id"), "ready": ready, "nodes": node_list, "packs": packs, "models": models}
