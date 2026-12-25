import copy
import json
import random

from .catalog import resolve_default

INPUT_KINDS = {
    "image": ("still",),
    "mask": ("still",),
    "frames": ("sequence",),
    "movie": ("movie",),
    "video": ("sequence", "movie"),
    "media": ("still", "sequence", "movie"),
}
MAX_SEED = 2 ** 53 - 1
RANDOM_SEED_MAX = 2 ** 50


class SlotError(ValueError):
    def __init__(self, code, slot, message):
        super().__init__(message)
        self.code = code
        self.slot = slot
        self.message = message


def _empty(value):
    return value is None or value == "" or value == [] or value == {}


def _number(slot, value, integer):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SlotError("bad_slot", slot["name"], "The slot %s needs a number." % slot["name"])
    if integer:
        if isinstance(value, float) and not value.is_integer():
            raise SlotError("bad_slot", slot["name"], "The slot %s needs a whole number." % slot["name"])
        value = int(value)
    else:
        value = float(value)
    lo, hi = slot.get("min"), slot.get("max")
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        raise SlotError("bad_slot", slot["name"], "The slot %s is outside its range." % slot["name"])
    return value


def _input_ref(slot, value, resolver, identity):
    kinds = INPUT_KINDS[slot["type"]]
    try:
        info = resolver(value)
    except (ValueError, TypeError):
        raise SlotError("bad_input", slot["name"], "The input for %s was not found." % slot["name"])
    if info["kind"] not in kinds:
        raise SlotError("bad_input", slot["name"], "The input for %s has the wrong kind." % slot["name"])
    identity[value] = info.get("sha256") or value
    return value


def convert(slot, value, resolver, identity, rng):
    t = slot.get("type")
    name = slot["name"]
    if t == "text":
        if not isinstance(value, str):
            raise SlotError("bad_slot", name, "The slot %s needs text." % name)
        return value, value
    if t in ("int", "float"):
        v = _number(slot, value, t == "int")
        return v, v
    if t == "bool":
        if not isinstance(value, bool):
            raise SlotError("bad_slot", name, "The slot %s needs true or false." % name)
        return value, value
    if t == "seed":
        if isinstance(value, bool) or not isinstance(value, int) or value < -1 or value > MAX_SEED:
            raise SlotError("bad_slot", name, "The slot %s needs a seed from 0 to 2^53-1, or -1." % name)
        if value == -1:
            value = rng.randint(0, RANDOM_SEED_MAX)
        return value, value
    if t == "choice":
        if value not in (slot.get("choices") or []):
            raise SlotError("bad_slot", name, "The slot %s needs one of its choices." % name)
        return value, value
    if t in INPUT_KINDS:
        ref = _input_ref(slot, value, resolver, identity)
        return ref, identity[ref]
    if t == "points":
        if not isinstance(value, list) or len(value) > 16:
            raise SlotError("bad_slot", name, "The slot %s takes at most 16 points." % name)
        pts = []
        for p in value:
            if not isinstance(p, (list, tuple)) or len(p) != 2 or not all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in p):
                raise SlotError("bad_slot", name, "Each point in %s is [x, y]." % name)
            pts.append([p[0], p[1]])
        text = json.dumps([{"x": p[0], "y": p[1]} for p in pts])
        return text, pts
    if t == "keyframes":
        if not isinstance(value, list):
            raise SlotError("bad_slot", name, "The slot %s takes a list of keyframes." % name)
        out, key = [], []
        for k in value:
            if not isinstance(k, dict) or isinstance(k.get("frame"), bool) or not isinstance(k.get("frame"), int):
                raise SlotError("bad_slot", name, "Each keyframe in %s has a frame and an input." % name)
            if k["frame"] < 0 or k["frame"] % 8 != 0:
                raise SlotError("bad_slot", name, "Keyframe frames are multiples of 8.")
            ref = _input_ref({"name": name, "type": "image"}, k.get("input"), resolver, identity)
            out.append({"frame": k["frame"], "input": ref})
            key.append({"frame": k["frame"], "input": identity[ref]})
        return json.dumps(out), key
    if t == "size":
        if not isinstance(value, (list, tuple)) or len(value) != 2 or not all(isinstance(c, int) and not isinstance(c, bool) and c > 0 and c % 8 == 0 for c in value):
            raise SlotError("bad_slot", name, "The slot %s takes [width, height], both multiples of 8." % name)
        return [int(value[0]), int(value[1])], [int(value[0]), int(value[1])]
    raise SlotError("bad_slot", name, "The slot %s has an unknown type." % name)


def fill(workflow, given, resolver, profile="small", rng=None):
    rng = rng or random.SystemRandom()
    given = dict(given or {})
    known = {s["name"] for s in workflow.get("slots", [])}
    for k in given:
        if k not in known:
            raise SlotError("bad_slot", k, "The workflow has no slot called %s." % k)
    graph = copy.deepcopy(workflow["graph"])
    identity = {}
    key_values = {}
    emptied = []
    seed_used = None
    for slot in workflow.get("slots", []):
        name = slot["name"]
        default = resolve_default(slot.get("default"), profile)
        value = given[name] if given.get(name) is not None else default
        if value == "" and slot.get("type") == "text" and not slot.get("required") and default:
            value = default
        targets = slot.get("targets", [])
        if _empty(value):
            if slot.get("required"):
                raise SlotError("bad_slot", name, "The slot %s is required." % name)
            emptied.extend(targets)
            key_values[name] = None
            continue
        graph_value, key_value = convert(slot, value, resolver, identity, rng)
        key_values[name] = key_value
        if slot.get("type") == "seed" and seed_used is None:
            seed_used = graph_value
        if slot.get("type") == "size":
            pairs = list(zip(targets, graph_value))
        else:
            pairs = [(t, graph_value) for t in targets]
        for target, v in pairs:
            node = graph.get(str(target["node"]))
            if node is None:
                raise SlotError("bad_slot", name, "The slot %s points at a missing node." % name)
            node.setdefault("inputs", {})[target["input"]] = v
    return graph, emptied, key_values, seed_used


def prune(graph, emptied, is_output):
    for target in emptied:
        node = graph.get(str(target["node"]))
        if node is not None:
            node.get("inputs", {}).pop(target["input"], None)
        tid = str(target["node"])
        for other in graph.values():
            ins = other.get("inputs", {})
            for k in [k for k, v in ins.items() if isinstance(v, list) and len(v) == 2 and str(v[0]) == tid]:
                ins.pop(k)
    outputs = [nid for nid, n in graph.items() if is_output(n.get("class_type", ""))]
    keep = set()
    stack = list(outputs)
    while stack:
        nid = stack.pop()
        if nid in keep or nid not in graph:
            continue
        keep.add(nid)
        for v in graph[nid].get("inputs", {}).values():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], int):
                stack.append(v[0])
    return {nid: n for nid, n in graph.items() if nid in keep}
