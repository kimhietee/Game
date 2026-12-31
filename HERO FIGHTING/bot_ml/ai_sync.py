"""
Official AI Release Updater, Persistent AI Settings, and Trusted-Trainer Merge
for HERO FIGHTING.

Design:
- Players receive official, consistent ML Bot AI updates (9 combat `.npz` models +
  counter-itemizer model/stats) from a static HTTPS manifest (`ai_models/manifest.json`)
  in a non-blocking background thread — zero servers to host, zero gameplay lag.
- `player_profile.json` and `ai_settings.json` stay strictly local to each machine.
- Selected trainers can export compact `.zip` patches (`--export-patch`) that the
  developer safely merges via Federated Weighted Delta Averaging + exact item-stat
  delta summation (`--merge-patches`), then publishes as a new Official AI version
  (`--publish-manifest`).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from typing import Dict, List, Optional, Tuple

import numpy as np

import global_vars
from path_helper import resource_path
from bot_ml.features import ACTION_DIM, OBS_DIM
from bot_ml.hero_profiles import HERO_NAMES
from bot_ml.itemizer import ITEMIZER_FEAT_DIM, get_itemizer
from bot_ml.nn import ActorCriticNet, ItemScorerNet

BALANCE_VERSION = "1.2-rebalance"
DEFAULT_UPDATE_BASE_URL = (
    "https://raw.githubusercontent.com/kimhietee/Game/feat/item-rebalance/HERO%20FIGHTING/ai_models"
)

TRACKED_MODEL_FILES: Tuple[str, ...] = tuple(
    [f"combat/{h}.npz" for h in HERO_NAMES]
    + [
        "itemizer/itemizer_model.npz",
        "itemizer/itemizer_stats.json",
    ]
)

_STATE_LOCK = threading.Lock()
_SYNC_STATE: Dict = {
    "state": "idle",
    "local_version": 0,
    "remote_version": None,
    "message": "Official AI ready",
    "in_progress": False,
    "pending_reload": False,
    "files_updated": 0,
    "last_checked": None,
}


def ai_models_dir(models_dir: Optional[str] = None) -> str:
    return os.path.abspath(models_dir) if models_dir else resource_path("ai_models")


def manifest_path(models_dir: Optional[str] = None) -> str:
    return os.path.join(ai_models_dir(models_dir), "manifest.json")


def settings_path(models_dir: Optional[str] = None) -> str:
    return os.path.join(ai_models_dir(models_dir), "ai_settings.json")


def backups_dir(models_dir: Optional[str] = None) -> str:
    return os.path.join(ai_models_dir(models_dir), ".backups")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_json(path: str, payload: Dict) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp_path, path)


# ──────────────────────────────────────────────────────────────────────────────
#  Persistent Local AI Settings (`ai_models/ai_settings.json`)
# ──────────────────────────────────────────────────────────────────────────────


def default_ai_settings() -> Dict:
    return {
        "bot_ai_mode": "ml",
        "bot_online_learning": True,
        "auto_update_ai": True,
        "update_base_url": getattr(global_vars, "BOT_AI_UPDATE_URL", DEFAULT_UPDATE_BASE_URL),
    }


def load_ai_settings(models_dir: Optional[str] = None) -> Dict:
    cfg = default_ai_settings()
    path = settings_path(models_dir)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                if raw.get("bot_ai_mode") in ("ml", "legacy"):
                    cfg["bot_ai_mode"] = raw["bot_ai_mode"]
                if isinstance(raw.get("bot_online_learning"), bool):
                    cfg["bot_online_learning"] = raw["bot_online_learning"]
                if isinstance(raw.get("auto_update_ai"), bool):
                    cfg["auto_update_ai"] = raw["auto_update_ai"]
                url = raw.get("update_base_url")
                if isinstance(url, str) and url.strip():
                    cfg["update_base_url"] = url.strip().rstrip("/")
        except Exception as exc:
            print(f"[AISync] Warning: failed to read {path} ({exc}); using defaults.")
    return cfg


def save_ai_settings(cfg: Dict, models_dir: Optional[str] = None) -> Dict:
    merged = default_ai_settings()
    if isinstance(cfg, dict):
        if cfg.get("bot_ai_mode") in ("ml", "legacy"):
            merged["bot_ai_mode"] = cfg["bot_ai_mode"]
        if "bot_online_learning" in cfg:
            merged["bot_online_learning"] = bool(cfg["bot_online_learning"])
        if "auto_update_ai" in cfg:
            merged["auto_update_ai"] = bool(cfg["auto_update_ai"])
        url = cfg.get("update_base_url")
        if isinstance(url, str) and url.strip():
            merged["update_base_url"] = url.strip().rstrip("/")
    _atomic_write_json(settings_path(models_dir), merged)
    return merged


def apply_ai_settings_to_globals(models_dir: Optional[str] = None) -> Dict:
    """Load persisted AI settings at game startup and apply them to `global_vars`."""
    cfg = load_ai_settings(models_dir)
    global_vars.BOT_AI_MODE = cfg["bot_ai_mode"]
    global_vars.BOT_ONLINE_LEARNING = bool(cfg["bot_online_learning"])
    global_vars.BOT_AI_AUTO_UPDATE = bool(cfg["auto_update_ai"])
    global_vars.BOT_AI_UPDATE_URL = cfg["update_base_url"]

    loc = read_local_manifest(models_dir)
    loc_ver = int(loc.get("version", 0) or 0)
    with _STATE_LOCK:
        _SYNC_STATE["local_version"] = loc_ver
        if _SYNC_STATE["state"] == "idle":
            v_lbl = f"v{loc_ver}" if loc_ver > 0 else "local"
            _SYNC_STATE["message"] = f"Official AI {v_lbl}"
    return cfg


def save_globals_to_ai_settings(models_dir: Optional[str] = None) -> Dict:
    """Persist current `global_vars` AI toggles immediately."""
    cfg = {
        "bot_ai_mode": getattr(global_vars, "BOT_AI_MODE", "ml"),
        "bot_online_learning": bool(getattr(global_vars, "BOT_ONLINE_LEARNING", True)),
        "auto_update_ai": bool(getattr(global_vars, "BOT_AI_AUTO_UPDATE", True)),
        "update_base_url": getattr(global_vars, "BOT_AI_UPDATE_URL", DEFAULT_UPDATE_BASE_URL),
    }
    try:
        return save_ai_settings(cfg, models_dir)
    except Exception as exc:
        print(f"[AISync] Warning: failed to persist AI settings ({exc})")
        return cfg


# ──────────────────────────────────────────────────────────────────────────────
#  Official Manifest Build / Publish / Validation
# ──────────────────────────────────────────────────────────────────────────────


def read_local_manifest(models_dir: Optional[str] = None) -> Dict:
    path = manifest_path(models_dir)
    if not os.path.isfile(path):
        return {"version": 0, "balance_version": BALANCE_VERSION, "files": {}}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"version": 0, "balance_version": BALANCE_VERSION, "files": {}}


def build_manifest(
    models_dir: Optional[str] = None,
    version: Optional[int] = None,
    notes: str = "",
    balance_version: Optional[str] = None,
) -> Dict:
    base = ai_models_dir(models_dir)
    prev = read_local_manifest(base)
    next_ver = int(version) if version is not None else (int(prev.get("version", 0) or 0) + 1)
    bal_ver = balance_version or getattr(global_vars, "BOT_AI_BALANCE_VERSION", BALANCE_VERSION)

    files_entry: Dict[str, Dict] = {}
    for rel in TRACKED_MODEL_FILES:
        abs_p = os.path.join(base, rel.replace("/", os.sep))
        if not os.path.isfile(abs_p):
            continue
        files_entry[rel] = {
            "sha256": sha256_file(abs_p),
            "size": int(os.path.getsize(abs_p)),
        }

    return {
        "schema": 1,
        "version": max(1, next_ver),
        "balance_version": str(bal_ver),
        "published_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "notes": str(notes or "").strip(),
        "files": files_entry,
    }


def publish_manifest(
    models_dir: Optional[str] = None,
    version: Optional[int] = None,
    notes: str = "",
    balance_version: Optional[str] = None,
) -> Tuple[str, Dict]:
    base = ai_models_dir(models_dir)
    manifest = build_manifest(
        models_dir=base,
        version=version,
        notes=notes,
        balance_version=balance_version,
    )
    mpath = manifest_path(base)
    _atomic_write_json(mpath, manifest)
    with _STATE_LOCK:
        _SYNC_STATE["local_version"] = int(manifest["version"])
        _SYNC_STATE["message"] = f"Official AI v{manifest['version']} | Up to date"
    return mpath, manifest


def validate_model_file(rel_path: str, file_path: str) -> None:
    """Strictly verify downloaded or patched model integrity before activating it."""
    norm = rel_path.replace("\\", "/")
    if norm.startswith("combat/") and norm.endswith(".npz"):
        net = ActorCriticNet.load(file_path, expected_obs_dim=OBS_DIM, expected_action_dim=ACTION_DIM)
        for k, arr in net.params.items():
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"Non-finite weights in {norm} ({k})")
    elif norm == "itemizer/itemizer_model.npz":
        net = ItemScorerNet.load(file_path, expected_feat_dim=ITEMIZER_FEAT_DIM)
        for k, arr in net.params.items():
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"Non-finite itemizer weights ({k})")
    elif norm == "itemizer/itemizer_stats.json":
        with open(file_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("itemizer_stats.json must be a JSON object")


# ──────────────────────────────────────────────────────────────────────────────
#  Background Official AI Downloader (Zero Lag, Atomic Swap)
# ──────────────────────────────────────────────────────────────────────────────


def _reload_runtime_caches() -> None:
    try:
        from bot_ml.controller import clear_model_cache
        clear_model_cache()
    except Exception:
        pass
    try:
        get_itemizer(force_reload=True)
    except Exception:
        pass


def consume_pending_reload() -> bool:
    """Apply deferred model reload between matches if an update finished mid-fight."""
    should_reload = False
    with _STATE_LOCK:
        if _SYNC_STATE.get("pending_reload", False):
            _SYNC_STATE["pending_reload"] = False
            should_reload = True
    if should_reload:
        _reload_runtime_caches()
    return should_reload


def get_sync_status() -> Dict:
    with _STATE_LOCK:
        return dict(_SYNC_STATE)


def _http_get_bytes(url: str, timeout: float = 6.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "HeroFighting-OfficialAIUpdater/1.0",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def check_and_update_official_ai(
    base_url: Optional[str] = None,
    models_dir: Optional[str] = None,
    force: bool = False,
    timeout: float = 6.0,
    in_match: bool = False,
    reload_caches: bool = True,
) -> Dict:
    """
    Synchronously check remote Official AI `manifest.json` and atomically download
    only changed/missing files after SHA-256 + tensor validation.
    Safe to call from a background thread; never raises on network errors.
    """
    base = ai_models_dir(models_dir)
    url_root = (base_url or getattr(global_vars, "BOT_AI_UPDATE_URL", DEFAULT_UPDATE_BASE_URL)).strip().rstrip("/")
    local_manifest = read_local_manifest(base)
    local_ver = int(local_manifest.get("version", 0) or 0)
    expected_bal = str(getattr(global_vars, "BOT_AI_BALANCE_VERSION", BALANCE_VERSION))

    with _STATE_LOCK:
        _SYNC_STATE.update(
            {
                "state": "checking",
                "local_version": local_ver,
                "in_progress": True,
                "message": "Checking Official AI updates...",
            }
        )

    try:
        raw_manifest = _http_get_bytes(f"{url_root}/manifest.json", timeout=timeout)
        remote = json.loads(raw_manifest.decode("utf-8"))
        if not isinstance(remote, dict) or not isinstance(remote.get("files"), dict):
            raise ValueError("Invalid remote manifest format")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        v_lbl = f"v{local_ver}" if local_ver > 0 else "local"
        with _STATE_LOCK:
            _SYNC_STATE.update(
                {
                    "state": "offline",
                    "in_progress": False,
                    "message": f"Official AI {v_lbl} | Offline",
                    "last_checked": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                }
            )
            return dict(_SYNC_STATE)
    except Exception as exc:
        v_lbl = f"v{local_ver}" if local_ver > 0 else "local"
        with _STATE_LOCK:
            _SYNC_STATE.update(
                {
                    "state": "error",
                    "in_progress": False,
                    "message": f"Official AI {v_lbl} | Check failed",
                    "last_checked": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                }
            )
            print(f"[AISync] Manifest check error: {exc}")
            return dict(_SYNC_STATE)

    remote_ver = int(remote.get("version", 0) or 0)
    remote_bal = str(remote.get("balance_version", ""))
    if remote_bal and remote_bal != expected_bal:
        with _STATE_LOCK:
            _SYNC_STATE.update(
                {
                    "state": "incompatible",
                    "remote_version": remote_ver,
                    "in_progress": False,
                    "message": f"Official AI v{remote_ver} needs game update ({remote_bal})",
                    "last_checked": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                }
            )
            return dict(_SYNC_STATE)

    remote_files: Dict[str, Dict] = remote.get("files", {})
    to_download: List[Tuple[str, str]] = []
    for rel in TRACKED_MODEL_FILES:
        meta = remote_files.get(rel)
        if not isinstance(meta, dict):
            continue
        r_sha = str(meta.get("sha256", "")).strip().lower()
        if not r_sha:
            continue
        dst = os.path.join(base, rel.replace("/", os.sep))
        need = force or (not os.path.isfile(dst)) or (sha256_file(dst).lower() != r_sha)
        if need:
            to_download.append((rel, r_sha))

    if not to_download and remote_ver <= local_ver:
        with _STATE_LOCK:
            _SYNC_STATE.update(
                {
                    "state": "up_to_date",
                    "local_version": max(local_ver, remote_ver),
                    "remote_version": remote_ver,
                    "files_updated": 0,
                    "in_progress": False,
                    "message": f"Official AI v{max(local_ver, remote_ver)} | Up to date",
                    "last_checked": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                }
            )
            return dict(_SYNC_STATE)

    staging_dir = tempfile.mkdtemp(prefix="ai_update_", dir=base if os.path.isdir(base) else None)
    staged_pairs: List[Tuple[str, str, str]] = []
    try:
        total = len(to_download)
        for idx, (rel, expected_sha) in enumerate(to_download, start=1):
            with _STATE_LOCK:
                _SYNC_STATE.update(
                    {
                        "state": "downloading",
                        "remote_version": remote_ver,
                        "message": f"Updating Official AI v{remote_ver} ({idx}/{total})...",
                    }
                )
            file_bytes = _http_get_bytes(f"{url_root}/{rel}", timeout=max(timeout, 12.0))
            got_sha = hashlib.sha256(file_bytes).hexdigest().lower()
            if got_sha != expected_sha:
                raise ValueError(f"Checksum mismatch for {rel}: expected {expected_sha[:10]}, got {got_sha[:10]}")

            tmp_f = os.path.join(staging_dir, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(tmp_f), exist_ok=True)
            with open(tmp_f, "wb") as fh:
                fh.write(file_bytes)
            validate_model_file(rel, tmp_f)

            dst_f = os.path.join(base, rel.replace("/", os.sep))
            staged_pairs.append((rel, tmp_f, dst_f))

        # All files verified — swap atomically and clear stale local overlays for updated files!
        for rel, tmp_f, dst_f in staged_pairs:
            os.makedirs(os.path.dirname(dst_f), exist_ok=True)
            os.replace(tmp_f, dst_f)
            stale_local = os.path.join(base, "local", rel.replace("/", os.sep))
            if os.path.isfile(stale_local):
                try:
                    os.remove(stale_local)
                except OSError:
                    pass

        _atomic_write_json(manifest_path(base), remote)

        if reload_caches:
            if in_match:
                with _STATE_LOCK:
                    _SYNC_STATE["pending_reload"] = True
            else:
                _reload_runtime_caches()

        with _STATE_LOCK:
            _SYNC_STATE.update(
                {
                    "state": "updated",
                    "local_version": remote_ver,
                    "remote_version": remote_ver,
                    "files_updated": len(staged_pairs),
                    "in_progress": False,
                    "message": f"Updated to Official AI v{remote_ver} ({len(staged_pairs)} files)",
                    "last_checked": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                }
            )
            return dict(_SYNC_STATE)
    except Exception as exc:
        print(f"[AISync] Update aborted safely: {exc}")
        v_lbl = f"v{local_ver}" if local_ver > 0 else "local"
        with _STATE_LOCK:
            _SYNC_STATE.update(
                {
                    "state": "error",
                    "in_progress": False,
                    "message": f"Official AI {v_lbl} | Update failed",
                    "last_checked": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                }
            )
            return dict(_SYNC_STATE)
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)


def start_background_update(
    force: bool = False,
    base_url: Optional[str] = None,
    models_dir: Optional[str] = None,
    in_match: bool = False,
) -> bool:
    """Launch a non-blocking daemon thread to check & download Official AI updates."""
    with _STATE_LOCK:
        if _SYNC_STATE.get("in_progress", False):
            return False
        _SYNC_STATE["in_progress"] = True
        _SYNC_STATE["state"] = "checking"
        _SYNC_STATE["message"] = "Checking Official AI updates..."

    t = threading.Thread(
        target=check_and_update_official_ai,
        kwargs={
            "base_url": base_url,
            "models_dir": models_dir,
            "force": force,
            "in_match": in_match,
        },
        name="OfficialAIUpdater",
        daemon=True,
    )
    t.start()
    return True


# ──────────────────────────────────────────────────────────────────────────────
#  Trusted-Trainer Patch Export & Official Developer Federated Merge
# ──────────────────────────────────────────────────────────────────────────────


def export_trainer_patch(
    output_zip_path: str,
    trainer_name: str = "trainer",
    models_dir: Optional[str] = None,
    notes: str = "",
) -> Dict:
    """
    Package a trusted trainer's local trained models + item stats into a compact `.zip`
    patch that the developer can safely merge into the Official AI release.
    """
    base = ai_models_dir(models_dir)
    loc = read_local_manifest(base)
    out_abs = os.path.abspath(output_zip_path)
    parent = os.path.dirname(out_abs)
    if parent:
        os.makedirs(parent, exist_ok=True)

    meta = {
        "schema": 1,
        "trainer_name": str(trainer_name or "trainer").strip(),
        "base_version": int(loc.get("version", 0) or 0),
        "balance_version": str(loc.get("balance_version", BALANCE_VERSION)),
        "exported_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "notes": str(notes or "").strip(),
        "files": {},
        "hero_meta": {},
    }

    included = 0
    with zipfile.ZipFile(out_abs, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in TRACKED_MODEL_FILES:
            local_src = os.path.join(base, "local", rel.replace("/", os.sep))
            official_src = os.path.join(base, rel.replace("/", os.sep))
            src = local_src if os.path.isfile(local_src) else official_src
            if not os.path.isfile(src):
                continue
            validate_model_file(rel, src)
            meta["files"][rel] = {
                "sha256": sha256_file(src),
                "size": int(os.path.getsize(src)),
            }
            if rel.startswith("combat/") and rel.endswith(".npz"):
                net = ActorCriticNet.load(src, expected_obs_dim=OBS_DIM, expected_action_dim=ACTION_DIM)
                meta["hero_meta"][rel] = dict(net.metadata)
            zf.write(src, arcname=rel)
            included += 1
        zf.writestr("patch_meta.json", json.dumps(meta, indent=2))

    return {
        "zip_path": out_abs,
        "files_included": included,
        "base_version": meta["base_version"],
        "trainer_name": meta["trainer_name"],
    }


def _effort_weight(patch_meta: Dict, base_meta: Dict) -> float:
    """Compute a positive training-effort weight for a trainer's model update."""
    d_online = max(0, int(patch_meta.get("online_matches", 0)) - int(base_meta.get("online_matches", 0)))
    d_ppo = max(0, int(patch_meta.get("ppo_updates", 0)) - int(base_meta.get("ppo_updates", 0)))
    d_bc = max(0, int(patch_meta.get("bc_updates", 0)) - int(base_meta.get("bc_updates", 0)))
    d_im = max(0, int(patch_meta.get("human_imitation_matches", 0)) - int(base_meta.get("human_imitation_matches", 0)))
    d_real = max(0, int(patch_meta.get("real_matches_learned", 0)) - int(base_meta.get("real_matches_learned", 0)))
    effort = float(d_online * 12 + d_im * 8 + d_real * 6 + d_ppo + d_bc)
    return max(1.0, effort)


def _backup_current_models(base: str) -> str:
    loc = read_local_manifest(base)
    v = int(loc.get("version", 0) or 0)
    ts = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    dst_root = os.path.join(backups_dir(base), f"v{v}_{ts}")
    for rel in TRACKED_MODEL_FILES:
        src = os.path.join(base, rel.replace("/", os.sep))
        if os.path.isfile(src):
            dst = os.path.join(dst_root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
    mpath = manifest_path(base)
    if os.path.isfile(mpath):
        os.makedirs(dst_root, exist_ok=True)
        shutil.copy2(mpath, os.path.join(dst_root, "manifest.json"))
    return dst_root


def merge_trainer_patches(
    patch_zip_paths: List[str],
    models_dir: Optional[str] = None,
    base_retention: float = 0.25,
    max_delta_norm: float = 5.0,
    backup: bool = True,
) -> Dict:
    """
    Merge one or more trusted trainer `.zip` patches into `models_dir` using:
    - Federated Weighted Delta Averaging for neural networks (`ActorCriticNet` & `ItemScorerNet`)
      with per-tensor L2 delta clipping and strict NaN/shape validation.
    - Exact delta count summation for `itemizer/itemizer_stats.json` so win/loss counts
      accumulate cleanly without double-counting shared base history.
    """
    if not patch_zip_paths:
        raise ValueError("Provide at least one trainer patch .zip path to merge.")

    base = ai_models_dir(models_dir)
    expected_bal = str(getattr(global_vars, "BOT_AI_BALANCE_VERSION", BALANCE_VERSION))
    backup_path = _backup_current_models(base) if backup else ""

    extract_dirs: List[Tuple[str, str, Dict]] = []
    try:
        # 1. Extract & validate every patch first
        for zp in patch_zip_paths:
            zabs = os.path.abspath(zp)
            if not os.path.isfile(zabs):
                raise FileNotFoundError(f"Patch not found: {zabs}")
            tmp_dir = tempfile.mkdtemp(prefix="ai_patch_merge_")
            with zipfile.ZipFile(zabs, "r") as zf:
                zf.extractall(tmp_dir)
            meta_p = os.path.join(tmp_dir, "patch_meta.json")
            pmeta = {}
            if os.path.isfile(meta_p):
                with open(meta_p, "r", encoding="utf-8") as fh:
                    pmeta = json.load(fh)
            p_bal = str(pmeta.get("balance_version", ""))
            if p_bal and p_bal != expected_bal:
                raise ValueError(f"Patch {os.path.basename(zabs)} has balance_version={p_bal!r}, expected {expected_bal!r}")
            extract_dirs.append((os.path.basename(zabs), tmp_dir, pmeta))

        merged_combat = 0
        merged_itemizer = False
        merged_stats_keys = 0

        # 2. Federated merge for each of the 9 combat ActorCriticNet checkpoints
        for h in HERO_NAMES:
            rel = f"combat/{h}.npz"
            base_p = os.path.join(base, rel.replace("/", os.sep))
            if not os.path.isfile(base_p):
                continue
            base_net = ActorCriticNet.load(base_p, expected_obs_dim=OBS_DIM, expected_action_dim=ACTION_DIM)
            base_meta = dict(base_net.metadata)

            patch_nets: List[Tuple[ActorCriticNet, float]] = []
            for _zname, tdir, _pmeta in extract_dirs:
                cand_p = os.path.join(tdir, rel.replace("/", os.sep))
                if not os.path.isfile(cand_p):
                    continue
                validate_model_file(rel, cand_p)
                cnet = ActorCriticNet.load(cand_p, expected_obs_dim=OBS_DIM, expected_action_dim=ACTION_DIM)
                # Skip identical unchanged copies so untouched heroes aren't diluted
                changed = any(not np.allclose(cnet.params[k], base_net.params[k], atol=1e-7) for k in base_net.params)
                if not changed:
                    continue
                w = _effort_weight(cnet.metadata, base_meta)
                patch_nets.append((cnet, w))

            if not patch_nets:
                continue

            total_w = sum(w for _, w in patch_nets)
            scale_factor = 1.0 - float(np.clip(base_retention, 0.0, 0.85))
            new_net = base_net.clone()
            for k in base_net.params:
                agg_delta = np.zeros_like(base_net.params[k], dtype=np.float64)
                for cnet, w in patch_nets:
                    delta = (cnet.params[k].astype(np.float64) - base_net.params[k].astype(np.float64))
                    dnorm = float(np.linalg.norm(delta))
                    if dnorm > max_delta_norm > 0.0:
                        delta = delta * (max_delta_norm / dnorm)
                    agg_delta += (w / total_w) * delta
                new_net.params[k] = (base_net.params[k].astype(np.float64) + scale_factor * agg_delta).astype(np.float32)

            # Accumulate metadata deltas cleanly
            for key in ("matches_trained", "steps_trained", "online_matches", "online_wins", "bc_updates", "ppo_updates"):
                b_val = int(base_meta.get(key, 0) or 0)
                add_val = sum(max(0, int(cnet.metadata.get(key, 0) or 0) - b_val) for cnet, _ in patch_nets)
                new_net.metadata[key] = b_val + add_val
            new_net.metadata["merged_patches"] = int(base_meta.get("merged_patches", 0) or 0) + len(patch_nets)
            new_net.save(base_p)
            validate_model_file(rel, base_p)
            merged_combat += 1

        # 3. Federated merge for ItemScorerNet (`itemizer/itemizer_model.npz`)
        item_rel = "itemizer/itemizer_model.npz"
        item_base_p = os.path.join(base, item_rel.replace("/", os.sep))
        if os.path.isfile(item_base_p):
            base_inet = ItemScorerNet.load(item_base_p, expected_feat_dim=ITEMIZER_FEAT_DIM)
            base_imeta = dict(base_inet.metadata)
            ipatches: List[Tuple[ItemScorerNet, float]] = []
            for _zname, tdir, _pmeta in extract_dirs:
                cand_p = os.path.join(tdir, item_rel.replace("/", os.sep))
                if not os.path.isfile(cand_p):
                    continue
                validate_model_file(item_rel, cand_p)
                cinet = ItemScorerNet.load(cand_p, expected_feat_dim=ITEMIZER_FEAT_DIM)
                changed = any(not np.allclose(cinet.params[k], base_inet.params[k], atol=1e-7) for k in base_inet.params)
                if not changed:
                    continue
                w = _effort_weight(cinet.metadata, base_imeta)
                ipatches.append((cinet, w))

            if ipatches:
                total_w = sum(w for _, w in ipatches)
                scale_factor = 1.0 - float(np.clip(base_retention, 0.0, 0.85))
                for k in base_inet.params:
                    agg_delta = np.zeros_like(base_inet.params[k], dtype=np.float64)
                    for cinet, w in ipatches:
                        delta = cinet.params[k].astype(np.float64) - base_inet.params[k].astype(np.float64)
                        dnorm = float(np.linalg.norm(delta))
                        if dnorm > max_delta_norm > 0.0:
                            delta = delta * (max_delta_norm / dnorm)
                        agg_delta += (w / total_w) * delta
                    base_inet.params[k] = (base_inet.params[k].astype(np.float64) + scale_factor * agg_delta).astype(np.float32)

                b_real = int(base_imeta.get("real_matches_learned", 0) or 0)
                add_real = sum(max(0, int(c.metadata.get("real_matches_learned", 0) or 0) - b_real) for c, _ in ipatches)
                base_inet.metadata["real_matches_learned"] = b_real + add_real
                base_inet.save(item_base_p)
                validate_model_file(item_rel, item_base_p)
                merged_itemizer = True

        # 4. Exact delta summation for `itemizer/itemizer_stats.json`
        stats_rel = "itemizer/itemizer_stats.json"
        stats_base_p = os.path.join(base, stats_rel.replace("/", os.sep))
        base_stats: Dict[str, List[float]] = {}
        if os.path.isfile(stats_base_p):
            with open(stats_base_p, "r", encoding="utf-8") as fh:
                raw_s = json.load(fh)
            if isinstance(raw_s, dict):
                base_stats = {str(k): [float(v[0]), float(v[1])] for k, v in raw_s.items() if isinstance(v, (list, tuple)) and len(v) >= 2}

        merged_stats: Dict[str, List[float]] = {k: [v[0], v[1]] for k, v in base_stats.items()}
        for _zname, tdir, _pmeta in extract_dirs:
            cand_sp = os.path.join(tdir, stats_rel.replace("/", os.sep))
            if not os.path.isfile(cand_sp):
                continue
            validate_model_file(stats_rel, cand_sp)
            with open(cand_sp, "r", encoding="utf-8") as fh:
                cand_s = json.load(fh)
            for k, val in cand_s.items():
                if not isinstance(val, (list, tuple)) or len(val) < 2:
                    continue
                cw, cc = float(val[0]), float(val[1])
                bw, bc = base_stats.get(k, [0.0, 0.0])
                dc = cc - bc
                dw = cw - bw
                if dc > 1e-6:
                    # Clamp win delta within [0, dc] so no bad stats can corrupt counts
                    dw = float(np.clip(dw, 0.0, dc))
                    cur = merged_stats.get(k, [bw, bc])
                    merged_stats[k] = [round(cur[0] + dw, 6), round(cur[1] + dc, 6)]
                    merged_stats_keys += 1

        if merged_stats_keys > 0:
            _atomic_write_json(stats_base_p, merged_stats)

        _reload_runtime_caches()
        return {
            "patches_merged": len(extract_dirs),
            "combat_heroes_updated": merged_combat,
            "itemizer_net_updated": merged_itemizer,
            "itemizer_stats_keys_updated": merged_stats_keys,
            "backup_dir": backup_path,
        }
    finally:
        for _zname, tdir, _pmeta in extract_dirs:
            shutil.rmtree(tdir, ignore_errors=True)
