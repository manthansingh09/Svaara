"""Train the on-device recording-quality model and export it to Core ML.

What the model does
    Predicts, on the phone and before upload, whether the server's quality
    gate (svaara/analysis/quality.py) will accept a recording. Inputs are the
    six features from svaara/analysis/ondevice.py, which the iOS app computes
    with Accelerate/vDSP. Output: class "accept" / "retake" and its probability.

How it is trained
    1. Generate synthetic recordings (svaara/synth.py) with realistic
       problems: too short, too quiet, clipped, background noise, mains hum,
       silence, wrong task (talking during the "aaa" task), etc.
    2. Label each one by running the real server analysis on it.
    3. Fit a small gradient-boosted tree ensemble (scikit-learn).
    4. Translate the trees node by node into a Core ML TreeEnsembleClassifier
       (no scikit-learn converter needed, so any sklearn version works), then
       re-evaluate the exported spec in Python and check it matches sklearn.

Usage
    python scripts/make_coreml_model.py            # ~1,800 recordings, a few minutes
    python scripts/make_coreml_model.py --n 400    # quick run

Output
    ios/SvaaraApp/Resources/SvaaraVoiceQuality.mlmodel
    ios/SvaaraApp/Resources/SvaaraVoiceQuality.metrics.json

The labels come from synthetic audio, so the model learns the server's
rules, not clinical truth. Retrain on real recordings (with the same
labelling step) before relying on its numbers.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from svaara import synth  # noqa: E402
from svaara.analysis.audio import write_wav_bytes  # noqa: E402
from svaara.analysis.ondevice import FEATURE_NAMES, features, rule_verdict  # noqa: E402
from svaara.analysis.pipeline import analyze_task  # noqa: E402

SR = synth.SR
OUT_DIR = ROOT / "ios" / "SvaaraApp" / "Resources"
MODEL_VERSION = "1.0.0"


def _pink(n: int, rng) -> np.ndarray:
    white = rng.standard_normal(n)
    spec = np.fft.rfft(white)
    f = np.arange(len(spec))
    spec[1:] /= np.sqrt(f[1:])
    x = np.fft.irfft(spec, n)
    return x / (np.std(x) + 1e-12)


def make_recording(seed: int) -> tuple[np.ndarray, str, dict]:
    """One synthetic recording with randomly chosen real-world problems."""
    rng = np.random.default_rng(seed)
    task = "vowel" if rng.random() < 0.5 else "speech"
    f0 = float(rng.uniform(85, 260))
    voice = dict(jitter=float(rng.uniform(0.002, 0.02)), shimmer=float(rng.uniform(0.02, 0.09)),
                 noise=float(rng.uniform(0.005, 0.08)), seed=int(seed))
    content = rng.choice(["right", "right", "right", "right", "right", "right", "wrong", "none"])
    if content == "none":
        dur = float(rng.uniform(1, 20))
        x = np.zeros(int(dur * SR), np.float32)
    elif (task == "vowel") == (content == "right"):
        dur = float(rng.choice([rng.uniform(0.5, 3.0), rng.uniform(2.0, 7.0)]))
        x = synth.vowel(dur, f0=f0, **voice)
    else:
        dur = float(rng.choice([rng.uniform(1.5, 8.0), rng.uniform(5.0, 30.0)]))
        x = synth.speech(dur, f0=f0, syllable_rate=float(rng.uniform(2.5, 5.5)), pitch_var_st=float(rng.uniform(0.5, 4)),
                         **voice)
    lead, tail = rng.uniform(0, 1.2, size=2)
    x = np.concatenate([np.zeros(int(lead * SR)), x, np.zeros(int(tail * SR))]).astype(np.float64)
    peak = np.max(np.abs(x))
    if peak > 0:
        x *= 10 ** (rng.uniform(-62, 14) / 20) / peak       # peak level from -62 to +14 dBFS
    voice_rms = np.sqrt(np.mean(x[np.abs(x) > 0] ** 2)) if peak > 0 else 10 ** (rng.uniform(-60, -15) / 20)
    params = {"task": task, "content": str(content), "duration_s": round(len(x) / SR, 2)}
    if rng.random() < 0.75 or content == "none":
        snr = float(rng.uniform(-5, 45))
        bg = _pink(len(x), rng) if rng.random() < 0.6 else rng.standard_normal(len(x))
        x += bg * voice_rms * 10 ** (-snr / 20)
        params["snr_db"] = round(snr, 1)
    if rng.random() < 0.12:
        t = np.arange(len(x)) / SR
        x += voice_rms * rng.uniform(0.05, 0.6) * np.sin(2 * np.pi * 50 * t)
        params["hum"] = True
    x = np.clip(x, -1.0, 1.0).astype(np.float32)
    return x, task, params


def label_one(seed: int) -> dict:
    x, task, params = make_recording(seed)
    server = analyze_task(write_wav_bytes(x), task)
    return {"seed": seed, "features": features(x, task), "accepted": server["quality"]["status"] != "reject",
            "server_status": server["quality"]["status"], "params": params}


def build_dataset(n: int, workers: int) -> list[dict]:
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(label_one, range(n), chunksize=8))
    return rows


def to_coreml(model, path: Path, metrics: dict) -> None:
    """Translate a fitted binary GradientBoostingClassifier (init='zero') to Core ML."""
    import coremltools as ct
    from coremltools.models import datatypes
    from coremltools.models.tree_ensemble import TreeEnsembleClassifier

    builder = TreeEnsembleClassifier([(n, datatypes.Double()) for n in FEATURE_NAMES],
                                     class_labels=["retake", "accept"],
                                     output_features=["verdict", "verdictProbability"])
    lr = model.learning_rate
    for tree_id, est in enumerate(model.estimators_[:, 0]):
        t = est.tree_
        for node in range(t.node_count):
            left, right = t.children_left[node], t.children_right[node]
            if left == -1:
                builder.add_leaf_node(tree_id, node, [float(t.value[node][0][0]) * lr])
            else:  # sklearn sends x <= threshold to the left child
                builder.add_branch_node(tree_id, node, int(t.feature[node]), float(t.threshold[node]),
                                        "BranchOnValueLessThanEqual", int(left), int(right))
    builder.set_default_prediction_value([0.0])          # init='zero'
    builder.set_post_evaluation_transform("Regression_Logistic")

    spec = builder.spec
    spec.description.metadata.shortDescription = (
        "Predicts whether the Svaara server's quality gate will accept a voice recording, so the app can ask "
        "for a retake before uploading. Inputs are computed on device with Accelerate/vDSP "
        "(see svaara/analysis/ondevice.py). Trained on synthetic recordings labelled by the server.")
    spec.description.metadata.author = "Quiet Gesture (Svaara)"
    spec.description.metadata.license = "Proprietary. Screening aid only; not a diagnostic device."
    spec.description.metadata.versionString = MODEL_VERSION
    spec.description.metadata.userDefined.update({
        "svaara.features": ",".join(FEATURE_NAMES),
        "svaara.test_accuracy": f"{metrics['model']['accuracy']:.4f}",
        "svaara.test_auc": f"{metrics['model']['auc']:.4f}",
        "svaara.training_data": "synthetic",
    })
    docs = {"duration_s": "Recording length in seconds", "level_db": "95th percentile of 25 ms frame power, dBFS",
            "dynamic_range_db": "level_db minus 10th percentile frame power (noise proxy), dB",
            "clip_ratio": "Fraction of samples with |x| >= 0.99", "voiced_fraction": "Fraction of 40 ms frames that are voiced",
            "is_vowel": "1 for the sustained 'aaa' task, 0 for reading aloud"}
    for f in spec.description.input:
        f.shortDescription = docs[f.name]
    for f in spec.description.output:
        f.shortDescription = {"verdict": "accept or retake",
                              "verdictProbability": "Probability of each class"}[f.name]
    path.parent.mkdir(parents=True, exist_ok=True)
    ct.utils.save_spec(spec, str(path))


def eval_spec(path: Path, X: np.ndarray) -> np.ndarray:
    """Evaluate the saved Core ML spec in pure Python (Core ML itself only runs on Apple OSes)."""
    import coremltools as ct

    from coremltools.proto import TreeEnsemble_pb2

    behavior = TreeEnsemble_pb2.TreeEnsembleParameters.TreeNode.TreeNodeBehavior
    LEAF, LTE = behavior.Value("LeafNode"), behavior.Value("BranchOnValueLessThanEqual")
    spec = ct.utils.load_spec(str(path))
    te = spec.treeEnsembleClassifier.treeEnsemble
    trees: dict[int, dict[int, object]] = {}
    for node in te.nodes:
        trees.setdefault(node.treeId, {})[node.nodeId] = node
    base = te.basePredictionValue[0]
    out = np.empty(len(X))
    for i, x in enumerate(X):
        raw = base
        for nodes in trees.values():
            nd = nodes[0]
            while nd.nodeBehavior != LEAF:
                assert nd.nodeBehavior == LTE
                nd = nodes[nd.trueChildNodeId if x[nd.branchFeatureIndex] <= nd.branchFeatureValue else nd.falseChildNodeId]
            raw += nd.evaluationInfo[0].evaluationValue
        out[i] = 1 / (1 + np.exp(-raw))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1800)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    rows = build_dataset(args.n, args.workers)
    X = np.array([[r["features"][k] for k in FEATURE_NAMES] for r in rows])
    y = np.array([r["accepted"] for r in rows], dtype=int)
    Xtr, Xte, ytr, yte, rtr, rte = train_test_split(X, y, rows, test_size=0.25, random_state=7, stratify=y)
    model = GradientBoostingClassifier(n_estimators=80, max_depth=3, learning_rate=0.1, subsample=0.9,
                                       init="zero", random_state=7).fit(Xtr, ytr)
    p = model.predict_proba(Xte)[:, 1]
    rules = np.array([rule_verdict(r["features"])[0] for r in rte], dtype=int)
    metrics = {
        "model_version": MODEL_VERSION,
        "n_recordings": len(rows), "n_train": len(ytr), "n_test": len(yte),
        "accept_rate": round(float(y.mean()), 3),
        "model": {"accuracy": float(accuracy_score(yte, p >= 0.5)), "auc": float(roc_auc_score(yte, p))},
        "rules_baseline": {"accuracy": float(accuracy_score(yte, rules))},
        "feature_importance": dict(zip(FEATURE_NAMES, map(lambda v: round(float(v), 4), model.feature_importances_))),
        "note": "Synthetic recordings labelled by the server quality gate; not clinical data.",
    }
    path = OUT_DIR / "SvaaraVoiceQuality.mlmodel"
    to_coreml(model, path, metrics)
    diff = float(np.max(np.abs(eval_spec(path, Xte) - p)))
    metrics["coreml_vs_sklearn_max_abs_diff"] = diff
    assert diff < 1e-6, f"Core ML export does not match sklearn (max diff {diff})"
    # a few labelled examples so the Swift tests can check the model end to end on device
    metrics["examples"] = [{"features": r["features"], "sklearn_p_accept": round(float(pi), 6), "server_status": r["server_status"]}
                           for r, pi in list(zip(rte, p))[:12]]
    (OUT_DIR / "SvaaraVoiceQuality.metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps({k: v for k, v in metrics.items() if k != "examples"}, indent=2))
    print(f"wrote {path} ({path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
