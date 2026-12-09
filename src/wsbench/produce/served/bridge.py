"""A lens whose READER is another model than the subject, behind a bridge.

The subject model is only captured: the residual store holds cells of the subject's width.
`wsbench read engine=hf` loads the READER the bundle names (`lens.json` "weights": the reader's
files, its adapter unmerged under `adapter/`), and for every cell turns the stored vector into
the reader's slot vector with the bundle's `lens.json` "bridge" block:

    "bridge": {
      "file": "bridge.safetensors",   # in the bundle folder (or an absolute path)
      "sha256": "<of that file>",      # optional; checked once per engine load when given
      "in": "unit" | "scaled",        # x = norm * h / |h|   |   x = norm * h
      "out": "" | "unit",             # v = W x + b   |   v = out_scale * (W x + b) / |W x + b|
      "out_scale": 16000.0             # with "out": "unit"
    }

`norm` is the prompt's own `prompts[<layer>]["norm"]` (the lens's alpha for `unit`, its frozen
global scale for `scaled`), as for a lens without a bridge. `W`, `b` are affine maps in ONE
neutral file format, safetensors, written by `write`:

    weight  [d_reader, d_in]            one map for every layer, or
            [n, d_reader, d_in]         one map per layer, with the file's metadata "layers" =
                                        the JSON list of the n layer numbers (row i = layers[i])
    bias    [d_reader] or [n, d_reader]

Everything is computed in float32. A per-layer file is read one layer at a time through the
safetensors slice (a file of several GB is never loaded whole) and each layer's map stays on
the device once used. The engine checks the cell width against the map's `d_in` and the map's
output against the reader's embedding width. Nothing here names a model."""

import hashlib
import json
from pathlib import Path
from typing import Any

FILE = "bridge.safetensors"
INS = ("unit", "scaled")
OUTS = ("", "unit")


def write(path: str | Path, weight: Any, bias: Any, layers: list[int] | None = None) -> str:
    """Write the neutral bridge file and return its sha256. ``weight`` [d_out, d_in] with
    ``bias`` [d_out] (one map for every layer), or [n, d_out, d_in] with [n, d_out] and
    ``layers`` (the n layer numbers, row i = layers[i]). Stored in float32."""
    import torch
    from safetensors.torch import save_file

    weight, bias = torch.as_tensor(weight).float(), torch.as_tensor(bias).float()
    if layers is None:
        if weight.dim() != 2 or tuple(bias.shape) != (weight.shape[0],):
            raise ValueError(
                "one map: weight [d_out, d_in] and bias [d_out], "
                f"got {tuple(weight.shape)}, {tuple(bias.shape)}"
            )
    else:
        n = len(layers)
        if weight.dim() != 3 or weight.shape[0] != n or tuple(bias.shape) != (n, weight.shape[1]):
            raise ValueError(
                f"{n} layers: weight [{n}, d_out, d_in] and bias [{n}, d_out], got "
                f"{tuple(weight.shape)}, {tuple(bias.shape)}"
            )
        if len(set(layers)) != n:
            raise ValueError("a layer is listed twice")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"layers": json.dumps([int(x) for x in layers]) if layers is not None else "",
            "d_in": str(int(weight.shape[-1])), "d_out": str(int(weight.shape[-2]))}  # fmt: skip
    tmp = path.with_name(f"{path.name}.tmp")
    save_file({"weight": weight.contiguous(), "bias": bias.contiguous()}, str(tmp), metadata=meta)
    tmp.replace(path)
    return sha256(path)


def sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


def check_spec(spec: dict[str, Any], where: Any = "") -> None:
    """Raise unless ``spec`` (a `lens.json` "bridge" block) is one this module computes."""
    if "file" not in spec:
        raise ValueError(f"{where}: the bridge block names no file")
    if spec.get("in", "unit") not in INS:
        raise ValueError(f"{where}: bridge.in is one of {INS}, got {spec.get('in')!r}")
    if (spec.get("out") or "") not in OUTS:
        raise ValueError(f"{where}: bridge.out is one of {OUTS}, got {spec.get('out')!r}")
    if (spec.get("out") or "") == "unit" and not float(spec.get("out_scale") or 0) > 0:
        raise ValueError(f"{where}: bridge.out = unit needs a positive out_scale")


class Bridge:
    """The bridge of a bundle: ``vectors(h, layer, norm)`` is the reader's slot vector of the
    stored cells ``h`` ([rows, d_in]) of subject layer ``layer``."""

    def __init__(self, folder: str | Path, spec: dict[str, Any], device: str = "cpu") -> None:
        from safetensors import safe_open

        check_spec(spec, folder)
        path = Path(spec["file"])
        self.path = path if path.is_absolute() else Path(folder) / path
        self.kind_in = str(spec.get("in", "unit"))
        self.kind_out = str(spec.get("out") or "")
        self.out_scale = float(spec.get("out_scale") or 0.0)
        self.device = device
        if spec.get("sha256") and sha256(self.path) != spec["sha256"]:
            raise ValueError(f"{self.path}: sha256 is not the bundle's ({spec['sha256']})")
        with safe_open(str(self.path), framework="pt") as f:
            meta = f.metadata() or {}
            shape = list(f.get_slice("weight").get_shape())
            bias = list(f.get_slice("bias").get_shape())
        listed = json.loads(meta.get("layers") or "null")
        self.layers: list[int] | None = [int(x) for x in listed] if listed is not None else None
        want = 2 if self.layers is None else 3
        if (
            len(shape) != want
            or bias != shape[:-1]
            or (self.layers is not None and len(self.layers) != shape[0])
        ):
            raise ValueError(
                f"{self.path}: weight {shape}, bias {bias}, layers {self.layers}: not a bridge "
                "file (one map [d_out, d_in], or n maps with the metadata's n layers)"
            )
        self.d_out, self.d_in = int(shape[-2]), int(shape[-1])
        self._maps: dict[int | None, tuple[Any, Any]] = {}
        self.loads = 0  # maps read from the file so far (one per layer used, never per batch)

    def maps(self, layer: int) -> tuple[Any, Any]:
        """(weight [d_out, d_in], bias [d_out]) of ``layer`` in float32 on the device; read
        from the file on first use (that layer's slice only) and kept."""
        from safetensors import safe_open

        key = None if self.layers is None else int(layer)
        if key not in self._maps:
            if key is not None and key not in self.layers:  # type: ignore[operator]
                raise ValueError(f"{self.path}: no map for layer {layer} (it has {self.layers})")
            with safe_open(str(self.path), framework="pt") as f:
                if key is None:
                    w, b = f.get_tensor("weight"), f.get_tensor("bias")
                else:
                    i = self.layers.index(key)  # type: ignore[union-attr]
                    w, b = f.get_slice("weight")[i], f.get_slice("bias")[i]
            self._maps[key] = (w.float().to(self.device), b.float().to(self.device))
            self.loads += 1
        return self._maps[key]

    def vectors(self, h: Any, layer: int, norm: float) -> Any:
        """The slot vectors [rows, d_out] (float32) of cells ``h`` [rows, d_in]."""
        import torch

        if h.shape[-1] != self.d_in:
            raise ValueError(
                f"a cell is {h.shape[-1]} wide, the bridge maps {self.d_in} -> {self.d_out}: "
                "this store was not captured for this lens"
            )
        w, b = self.maps(layer)
        x = h.float().to(self.device)
        if self.kind_in == "unit":
            x = x / x.norm(dim=-1, keepdim=True).clamp_min(1e-9)
        x = float(norm) * x
        v = torch.nn.functional.linear(x, w, b)  # what a Linear module computes, bit for bit
        if self.kind_out == "unit":
            v = self.out_scale * v / v.norm(dim=-1, keepdim=True).clamp_min(1e-9)
        return v


def slot_check(meta: dict[str, Any], where: Any = "") -> None:
    """A bundle may record what the lens's card says of the slot (`lens.json` "slot_check":
    {"id": the slot token, "left": the token before it, "right": the token after it; each
    optional}): every prompt must hold the slot token exactly once, at its slot index, between
    those neighbours."""
    want = meta.get("slot_check")
    if not want:
        return
    for layer, p in meta["prompts"].items():
        ids, at = list(p["ids"]), int(p["slot"])
        bad = []
        if "id" in want and (ids[at] != int(want["id"]) or ids.count(int(want["id"])) != 1):
            bad.append(
                f"slot token {ids[at]} x{ids.count(int(want['id']))}, want {want['id']} once"
            )
        if "left" in want and (at < 1 or ids[at - 1] != int(want["left"])):
            bad.append(f"left neighbour {ids[at - 1] if at else None}, want {want['left']}")
        if "right" in want and (at + 1 >= len(ids) or ids[at + 1] != int(want["right"])):
            bad.append(
                f"right neighbour {ids[at + 1] if at + 1 < len(ids) else None}, "
                f"want {want['right']}"
            )
        if bad:
            raise ValueError(f"{where}: layer {layer}: {'; '.join(bad)}")
