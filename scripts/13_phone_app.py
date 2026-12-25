"""Build the iPhone app: the same dashboard as a small website that needs no server. Everything is inside: pages, wafers and model.

The result is the folder phone_app/. Put it on any web space with https. README.md shows how. It is not in Git.
"--all" compares the small model of the phone with the normal model on all validation wafers, not only on 1,000.
"""
import gzip
import hashlib
import io
import json
import re
import shutil
import sqlite3
import sys
import tarfile
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main as server  # noqa: E402
from wafer.common import CLASSES, FAIL, MODELS, RAW, REPORTS, ROOT, WaferMaps  # noqa: E402
from wafer.dataset import load_part  # noqa: E402
from wafer.inference import to_input  # noqa: E402

SOURCES = Path(__file__).resolve().parents[1] / "phone"
OUT = ROOT / "phone_app"
# ONNX Runtime for the browser, from the official npm registry. The fingerprint makes sure that it is always the same file.
RUNTIME = "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.31.1.tgz"
RUNTIME_SHA256 = "bdccdb9fbb9ab537247c0c734e9b1d2b1b338b4f2a09faa58f0dc1cfa27c312c"
PART = 4_500_000         # bytes. Small parts load better on a phone, and free web spaces do not take very large files
NO_LABEL = 255
RULES = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
         "connect-src 'self'; base-uri 'none'; form-action 'self'")


def runtime_files() -> dict[str, bytes]:
    path = RAW / RUNTIME.rsplit("/", 1)[1]
    if not path.is_file():
        print("download", RUNTIME, flush=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(urllib.request.urlopen(RUNTIME, timeout=120).read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != RUNTIME_SHA256:
        sys.exit(f"{path} is not the expected file. Delete it and start again.")
    names = ("ort.wasm.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm")
    with tarfile.open(path) as t:
        return {n: t.extractfile(f"package/dist/{n}").read() for n in names}


def half_size_model() -> bytes:
    """Save the weights with 16 instead of 32 bits. The network turns them back into 32 bits when it starts."""
    m = onnx.load(MODELS / "best.onnx")
    g, casts = m.graph, []
    for t in list(g.initializer):
        a = numpy_helper.to_array(t)
        if a.dtype == np.float32 and a.size > 1000:
            g.initializer.remove(t)
            g.initializer.append(numpy_helper.from_array(a.astype(np.float16), f"{t.name}_half"))
            casts.append(helper.make_node("Cast", [f"{t.name}_half"], [t.name], to=TensorProto.FLOAT))
    nodes = casts + list(g.node)
    del g.node[:], g.value_info[:]
    g.node.extend(nodes)
    onnx.checker.check_model(m)
    return m.SerializeToString()


def compare(small: bytes, wafers: int | None) -> None:
    """The small model must give the same answers. It is checked on validation wafers. None: on all of them, which takes some minutes."""
    x = load_part("val", server.WaferModel().size)["x"][:wafers]
    logits = []
    for model in ((MODELS / "best.onnx").read_bytes(), small):
        s = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
        logits.append(np.concatenate([s.run(["logits"], {"wafer": to_input(x[i:i + 200])})[0] for i in range(0, len(x), 200)]))
    same = (logits[0].argmax(1) == logits[1].argmax(1)).sum()
    print(f"small model: same answer for {same} of {len(x)} validation wafers, largest difference of a raw score {np.abs(logits[0] - logits[1]).max():.4f}")
    if same < 0.999 * len(x):
        sys.exit("The small model gives other answers. The app was not built.")


def wafer_file(settings: dict) -> tuple[dict, dict]:
    """All wafers of the test lots in one file: a text part (JSON) and columns of numbers. A map needs only one bit for each die."""
    with closing(sqlite3.connect(f"{server.DB.as_uri()}?mode=ro", uri=True)) as con:
        rows = con.execute(f"""SELECT w.wafer_id, w.lot, w.place, w.map_rows, w.map_cols, w.failed_dies, a.defect_id, p.confidence, w.label_id, m.cells
                               {server.ALL} JOIN wafer_maps m ON m.wafer_id = w.wafer_id ORDER BY w.wafer_id""").fetchall()
        cursor = con.execute("SELECT l.*, a.name AS top_type FROM lots l JOIN defect_types a ON a.defect_id = l.top_type_id ORDER BY l.rowid")
        names, lots = [c[0] for c in cursor.description], cursor.fetchall()
        first_look = [r[0] for r in con.execute("SELECT first_look FROM defect_types ORDER BY defect_id")]
    lot_number, outlines, outline, bits = {r[0]: i for i, r in enumerate(lots)}, {}, [], []
    for r in rows:
        cells = np.frombuffer(zlib.decompress(r[9]), np.uint8)
        there = cells > 0
        outline.append(outlines.setdefault((r[3], r[4], np.packbits(there).tobytes()), len(outlines)))
        bits.append(np.packbits(cells[there] == FAIL))
    column = list(zip(*rows))
    data = {"id": ("u4", column[0]), "confidence": ("u4", np.round(np.array(column[7]) * 1e6)), "lot": ("u2", [lot_number[x] for x in column[1]]),
            "outline": ("u2", outline), "failed": ("u2", column[5]), "place": ("u1", column[2]), "answer": ("u1", column[6]),
            "label": ("u1", [NO_LABEL if x is None else x for x in column[8]]),
            "outline_dies": ("u2", [int(np.unpackbits(np.frombuffer(o[2], np.uint8)).sum()) for o in outlines]),
            "outline_rows": ("u1", [o[0] for o in outlines]), "outline_cols": ("u1", [o[1] for o in outlines]),
            "outlines": ("u1", np.frombuffer(b"".join(o[2] for o in outlines), np.uint8)), "maps": ("u1", np.concatenate(bits))}
    data = {k: (t, np.asarray(v).astype(f"<{t}")) for k, (t, v) in data.items()}

    keep = [i for i, n in enumerate(names) if n != "top_type_id"]
    text = {"about": about_file(), "settings": settings, "summary": server.summary(), "first_look": first_look, "model_parts": [],
            "quality": json.loads((REPORTS / "dashboard_quality.json").read_text(encoding="utf-8")),
            "ideas": json.loads((server.HERE / "ideas.json").read_text(encoding="utf-8")),
            "lot_columns": [names[i] for i in keep], "lot_rows": [[r[i] for i in keep] for r in lots]}
    return text, data


def about_file() -> dict:
    run = server.query("SELECT * FROM model_runs WHERE is_final = 1")[0]
    limits = json.loads((MODELS / "final.json").read_text(encoding="utf-8"))["check_limits"]
    wafers = server.query("SELECT COUNT(*) AS n FROM wafer_maps")[0]["n"]
    return {"model": run["name"], "version": run["version"], "date": run["run_date"], "fingerprint": run["file_sha256"][:12], "limits": limits, "wafers": wafers}


def packed(text: dict, data: dict) -> bytes:
    """[length of the text] [text] [columns]. Every column starts at a number that can be divided by 4."""
    def write(at: int) -> bytes:
        arrays = {}
        for name, (kind, a) in data.items():
            arrays[name] = [kind, at, len(a)]
            at += -(-a.nbytes // 4) * 4
        raw = json.dumps(text | {"arrays": arrays}, separators=(",", ":")).encode()
        return raw + b" " * (-len(raw) % 4)
    size = 0
    while len(write(4 + size)) != size:       # the addresses are part of the text, so its length must be found first
        size = len(write(4 + size))
    out = io.BytesIO()
    out.write(size.to_bytes(4, "little") + write(4 + size))
    for _, a in data.values():
        out.write(a.tobytes() + b"\0" * (-a.nbytes % 4))
    return out.getvalue()


def small(data: bytes) -> bytes:
    return gzip.compress(data, 9, mtime=0)


def main() -> None:
    final = json.loads((MODELS / "final.json").read_text(encoding="utf-8"))
    files = {f"static/{p.relative_to(server.HERE / 'static').as_posix()}": p.read_bytes() for p in (server.HERE / "static").rglob("*") if p.is_file()}
    page = files.pop("static/index.html").decode()
    files[""] = page.replace("<head>\n", f'<head>\n<meta http-equiv="Content-Security-Policy" content="{RULES}">\n').encode()
    for name in ("source.js", "engine.js", "worker.js"):
        files[f"static/js/{name}"] = (SOURCES / name).read_bytes()

    runtime = runtime_files()
    network = half_size_model()
    with ThreadPoolExecutor() as pool:       # the slow steps run at the same time
        checked = pool.submit(compare, network, None if "--all" in sys.argv else 1000)
        model, engine = pool.map(small, [network, runtime.pop("ort-wasm-simd-threaded.wasm")])
        checked.result()
    files |= {f"static/lib/{name}": data for name, data in runtime.items()} | {"data/runtime.bin": engine}
    parts = {f"data/model-{i // PART + 1}.bin": model[i:i + PART] for i in range(0, len(model), PART)}
    text, data = wafer_file({"size": final["size"], "temperature": final["temperature"], "limits": final["check_limits"]})
    text["model_parts"] = list(parts)
    files |= parts | {"data/wafers.bin": small(packed(text, data))}

    listing = {name: [hashlib.sha256(d).hexdigest()[:12], len(d)] for name, d in sorted(files.items())}
    keeper = (SOURCES / "sw.js").read_text(encoding="utf-8")
    files["sw.js"] = re.sub(r"const FILES = \{\};", lambda _: f"const FILES = {json.dumps(listing)};", keeper).encode()
    files |= {"_headers": (SOURCES / "_headers").read_bytes(), ".nojekyll": b"", "robots.txt": b"User-agent: *\nDisallow: /\n"}

    shutil.rmtree(OUT, ignore_errors=True)
    for name, data in files.items():
        path = OUT / (name or "index.html")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(f"phone_app: {len(files)} files, {sum(map(len, files.values())) / 1e6:.1f} MB, largest file {max(map(len, files.values())) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
