import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF_DIR = os.path.join(ROOT, "workflows")
SCHEMA = os.path.join(ROOT, "tools", "node_schema.json")

TOP_KEYS = ("id", "version", "title", "task", "description", "media", "slots", "outputs", "needs", "graph")
MEDIA = {"still", "video", "text"}
SLOT_TYPES = {"text", "int", "float", "bool", "seed", "choice", "image", "mask", "frames", "movie", "video", "media", "points", "keyframes", "size"}
OUT_KINDS = {"image", "frames", "movie", "mask", "matte", "text"}
PROFILES = {"small", "medium", "large"}
LOOSE = {"*", "COMBO"}


def is_link(v):
    return isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], int)


def types_match(want, have):
    if want in LOOSE or have in LOOSE or "*" in (want, have):
        return True
    a = set(want.split(","))
    b = set(have.split(","))
    return bool(a & b)


def check_graph(graph, nodes, errs):
    outputs = 0
    for nid, node in graph.items():
        cls = node.get("class_type")
        spec = nodes.get(cls)
        if spec is None:
            errs.append("node %s: unknown class %s" % (nid, cls))
            continue
        if spec.get("output_node"):
            outputs += 1
        inputs = node.get("inputs", {})
        req = dict(spec.get("required", {}))
        opt = dict(spec.get("optional", {}))
        for dyn, options in spec.get("dynamic", {}).items():
            key = inputs.get(dyn)
            if dyn in req and key is None:
                continue
            if key is not None and key not in options:
                errs.append("node %s: %s has no option %s" % (nid, dyn, key))
                continue
            for sub in options.get(key, []):
                req["%s.%s" % (dyn, sub)] = "*"
        for name in req:
            if name not in inputs:
                errs.append("node %s (%s): required input %s is not set" % (nid, cls, name))
        for name, v in inputs.items():
            want = req.get(name, opt.get(name))
            if want is None and "." in name and name.split(".")[0] in spec.get("dynamic", {}):
                want = "*"
            if want is None:
                errs.append("node %s (%s): unknown input %s" % (nid, cls, name))
                continue
            if is_link(v):
                src = graph.get(v[0])
                if src is None:
                    errs.append("node %s: input %s links to missing node %s" % (nid, name, v[0]))
                    continue
                sspec = nodes.get(src.get("class_type"))
                if sspec is None:
                    continue
                outs = sspec.get("outputs", [])
                if v[1] < 0 or v[1] >= len(outs):
                    errs.append("node %s: input %s links to output %d of node %s, which has %d" % (nid, name, v[1], v[0], len(outs)))
                    continue
                if not types_match(want, outs[v[1]]):
                    errs.append("node %s: input %s wants %s but gets %s" % (nid, name, want, outs[v[1]]))
    if outputs == 0:
        errs.append("graph has no output node")


def check_slots(wf, nodes, errs):
    graph = wf["graph"]
    seen = set()
    for s in wf.get("slots", []):
        name = s.get("name")
        if not name or name in seen:
            errs.append("slot %r: missing or repeated name" % name)
        seen.add(name)
        if s.get("type") not in SLOT_TYPES:
            errs.append("slot %s: unknown type %s" % (name, s.get("type")))
        if s.get("type") == "choice" and not s.get("choices"):
            errs.append("slot %s: choice without choices" % name)
        d = s.get("default")
        if isinstance(d, dict) and d and set(d) != PROFILES:
            errs.append("slot %s: profile default needs small, medium and large" % name)
        targets = s.get("targets") or []
        if not targets:
            errs.append("slot %s: no targets" % name)
        if s.get("type") == "size" and len(targets) != 2:
            errs.append("slot %s: size needs exactly two targets" % name)
        for t in targets:
            node = graph.get(str(t.get("node")))
            if node is None:
                errs.append("slot %s: target node %s is missing" % (name, t.get("node")))
                continue
            spec = nodes.get(node.get("class_type"), {})
            inp = t.get("input", "")
            known = set(spec.get("required", {})) | set(spec.get("optional", {}))
            base = inp.split(".")[0]
            if inp not in known and base not in spec.get("dynamic", {}):
                errs.append("slot %s: node %s has no input %s" % (name, t.get("node"), inp))
            elif is_link(node.get("inputs", {}).get(inp)):
                errs.append("slot %s: target %s.%s is a link" % (name, t.get("node"), inp))


def check_meta(wf, fname, errs):
    for k in TOP_KEYS:
        if k not in wf:
            errs.append("missing key %s" % k)
    if wf.get("id") + ".json" != fname:
        errs.append("file name does not match id")
    if wf.get("media") not in MEDIA:
        errs.append("unknown media %s" % wf.get("media"))
    for o in wf.get("outputs", []):
        if o.get("kind") not in OUT_KINDS:
            errs.append("output %s: unknown kind" % o.get("name"))
    names = {o.get("name") for o in wf.get("outputs", [])}
    written = set()
    for n in wf.get("graph", {}).values():
        if n.get("class_type", "").startswith("FormBridge_") and "output_name" in n.get("inputs", {}):
            written.add(n["inputs"]["output_name"])
    if names != written:
        errs.append("outputs %s do not match output nodes %s" % (sorted(names), sorted(written)))
    classes = sorted({n.get("class_type") for n in wf.get("graph", {}).values()})
    if sorted(wf.get("needs", {}).get("nodes", [])) != classes:
        errs.append("needs.nodes does not match the graph")
    values = set()
    for n in wf.get("graph", {}).values():
        for v in n.get("inputs", {}).values():
            if isinstance(v, str):
                values.add(v)
    for m in wf.get("needs", {}).get("models", []):
        for k in ("folder", "file", "role", "size_mb", "gated", "source"):
            if k not in m:
                errs.append("model %s: missing %s" % (m.get("file"), k))
        if m.get("file") not in values:
            errs.append("model %s is not used by the graph" % m.get("file"))


def main():
    with open(SCHEMA, encoding="utf-8") as f:
        nodes = json.load(f)["nodes"]
    failed = 0
    files = sorted(x for x in os.listdir(WF_DIR) if x.endswith(".json"))
    if not files:
        print("FAIL no workflows found")
        return 1
    for fname in files:
        errs = []
        try:
            with open(os.path.join(WF_DIR, fname), encoding="utf-8") as f:
                wf = json.load(f)
            check_meta(wf, fname, errs)
            check_graph(wf.get("graph", {}), nodes, errs)
            check_slots(wf, nodes, errs)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            errs.append("unreadable: %s" % e)
        if errs:
            failed += 1
            print("FAIL %s" % fname)
            for e in errs:
                print("  %s" % e)
        else:
            print("OK   %s" % fname)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
