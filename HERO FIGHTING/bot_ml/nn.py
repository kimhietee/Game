"""
Pure-NumPy deep learning primitives for HERO FIGHTING ML Bot AI.

Implements:
- Orthogonal-initialized MLP layers with exact analytic backprop
- Adam optimizer with global L2 gradient clipping
- ActorCriticNet (policy + value network with masked softmax sampling)
- PPOTrainer (GAE + PPO-Clip + value loss + entropy bonus + Behavioral Cloning)
- ItemScorerNet (contextual neural scorer for counter-itemization with Adam updates)
"""

from __future__ import annotations

import os
import json
import math
from typing import Dict, List, Optional, Tuple

import numpy as np


def _ortho_init(fan_in: int, fan_out: int, gain: float = 1.0, rng: Optional[np.random.Generator] = None) -> np.ndarray:
    """Orthogonal matrix initialization (standard for PPO actor-critic stability)."""
    gen = rng if rng is not None else np.random.default_rng()
    a = gen.standard_normal((fan_in, fan_out)).astype(np.float32)
    u, _, vt = np.linalg.svd(a, full_matrices=False)
    q = u if u.shape == (fan_in, fan_out) else vt
    return (gain * q[:fan_in, :fan_out]).astype(np.float32)


def masked_softmax(logits: np.ndarray, mask: Optional[np.ndarray] = None) -> np.ndarray:
    """Numerically stable softmax with boolean/float action mask (1 = valid, 0 = masked)."""
    x = logits.astype(np.float64, copy=True)
    if mask is not None:
        m = mask > 0.5
        # Guard against all-zero masks (fallback to index 0)
        if x.ndim == 1:
            if not np.any(m):
                m = np.zeros_like(m)
                m[0] = True
            x = np.where(m, x, -1e9)
        else:
            all_zero = ~np.any(m, axis=-1, keepdims=True)
            if np.any(all_zero):
                m = m.copy()
                m[all_zero[:, 0], 0] = True
            x = np.where(m, x, -1e9)
    x_max = np.max(x, axis=-1, keepdims=True)
    ex = np.exp(np.clip(x - x_max, -60.0, 0.0))
    if mask is not None:
        ex = np.where(m, ex, 0.0)
    denom = np.sum(ex, axis=-1, keepdims=True)
    probs = ex / np.maximum(denom, 1e-12)
    return probs.astype(np.float32)


def masked_log_softmax(logits: np.ndarray, mask: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Return (probs, log_probs) stably under action masking."""
    x = logits.astype(np.float64, copy=True)
    if mask is not None:
        m = mask > 0.5
        if x.ndim == 1:
            if not np.any(m):
                m = np.zeros_like(m)
                m[0] = True
            x = np.where(m, x, -1e9)
        else:
            all_zero = ~np.any(m, axis=-1, keepdims=True)
            if np.any(all_zero):
                m = m.copy()
                m[all_zero[:, 0], 0] = True
            x = np.where(m, x, -1e9)
    else:
        m = None
    x_max = np.max(x, axis=-1, keepdims=True)
    shifted = x - x_max
    ex = np.exp(np.clip(shifted, -60.0, 0.0))
    if m is not None:
        ex = np.where(m, ex, 0.0)
    sum_ex = np.maximum(np.sum(ex, axis=-1, keepdims=True), 1e-12)
    log_sum = np.log(sum_ex)
    log_probs = shifted - log_sum
    probs = ex / sum_ex
    if m is not None:
        log_probs = np.where(m, log_probs, -1e9)
    return probs.astype(np.float32), log_probs.astype(np.float32)


class AdamOptimizer:
    """Adam optimizer with global norm gradient clipping and optional weight decay."""

    def __init__(
        self,
        param_names: List[str],
        shapes: Dict[str, Tuple[int, ...]],
        lr: float = 3e-4,
        betas: Tuple[float, float] = (0.9, 0.999),
        eps: float = 1e-8,
        weight_decay: float = 1e-5,
        max_grad_norm: float = 0.5,
    ):
        self.lr = float(lr)
        self.beta1, self.beta2 = float(betas[0]), float(betas[1])
        self.eps = float(eps)
        self.weight_decay = float(weight_decay)
        self.max_grad_norm = float(max_grad_norm)
        self.step_count = 0
        self.m: Dict[str, np.ndarray] = {k: np.zeros(shapes[k], dtype=np.float32) for k in param_names}
        self.v: Dict[str, np.ndarray] = {k: np.zeros(shapes[k], dtype=np.float32) for k in param_names}

    def step(self, params: Dict[str, np.ndarray], grads: Dict[str, np.ndarray], lr: Optional[float] = None) -> float:
        """Apply one Adam update in-place on `params` and return pre-clip global grad norm."""
        use_lr = self.lr if lr is None else float(lr)
        sq_norm = 0.0
        for k, g in grads.items():
            if g is not None:
                sq_norm += float(np.sum(g.astype(np.float64) ** 2))
        grad_norm = math.sqrt(sq_norm)

        clip_scale = 1.0
        if self.max_grad_norm > 0.0 and grad_norm > self.max_grad_norm:
            clip_scale = self.max_grad_norm / (grad_norm + 1e-12)

        self.step_count += 1
        b1_corr = 1.0 - (self.beta1 ** self.step_count)
        b2_corr = 1.0 - (self.beta2 ** self.step_count)

        for k, p in params.items():
            g = grads.get(k)
            if g is None:
                continue
            g = g.astype(np.float32) * clip_scale
            # Decoupled weight decay on weight matrices (2D), not biases
            if self.weight_decay > 0.0 and p.ndim >= 2:
                p -= use_lr * self.weight_decay * p
            self.m[k] = self.beta1 * self.m[k] + (1.0 - self.beta1) * g
            self.v[k] = self.beta2 * self.v[k] + (1.0 - self.beta2) * (g * g)
            m_hat = self.m[k] / b1_corr
            v_hat = self.v[k] / b2_corr
            p -= use_lr * m_hat / (np.sqrt(v_hat) + self.eps)
        return grad_norm


class ActorCriticNet:
    """
    2-hidden-layer Tanh Actor-Critic MLP with separate policy & value heads.

    Architecture:
      obs (D) -> Linear(D, H1) -> Tanh -> Linear(H1, H2) -> Tanh
        -> Policy head: Linear(H2, A)
        -> Value  head: Linear(H2, 1)
    """

    def __init__(
        self,
        obs_dim: int,
        action_dim: int,
        hidden1: int = 128,
        hidden2: int = 128,
        seed: Optional[int] = None,
    ):
        self.obs_dim = int(obs_dim)
        self.action_dim = int(action_dim)
        self.hidden1 = int(hidden1)
        self.hidden2 = int(hidden2)

        rng = np.random.default_rng(seed)
        tanh_gain = math.sqrt(2.0)

        self.params: Dict[str, np.ndarray] = {
            "W1": _ortho_init(self.obs_dim, self.hidden1, gain=tanh_gain, rng=rng),
            "b1": np.zeros((self.hidden1,), dtype=np.float32),
            "W2": _ortho_init(self.hidden1, self.hidden2, gain=tanh_gain, rng=rng),
            "b2": np.zeros((self.hidden2,), dtype=np.float32),
            # Small policy head init encourages near-uniform exploration at start
            "W_pi": _ortho_init(self.hidden2, self.action_dim, gain=0.05, rng=rng),
            "b_pi": np.zeros((self.action_dim,), dtype=np.float32),
            "W_v": _ortho_init(self.hidden2, 1, gain=1.0, rng=rng),
            "b_v": np.zeros((1,), dtype=np.float32),
        }

        # Running observation normalization stats (optional, identity initially)
        self.obs_mean = np.zeros((self.obs_dim,), dtype=np.float32)
        self.obs_var = np.ones((self.obs_dim,), dtype=np.float32)
        self.obs_count = 1.0

        self.metadata: Dict[str, float | int | str] = {
            "version": 1,
            "steps_trained": 0,
            "matches_trained": 0,
            "online_matches": 0,
            "online_wins": 0,
            "bc_updates": 0,
            "ppo_updates": 0,
        }

    def shapes(self) -> Dict[str, Tuple[int, ...]]:
        return {k: v.shape for k, v in self.params.items()}

    def clone(self) -> "ActorCriticNet":
        copy_net = ActorCriticNet(self.obs_dim, self.action_dim, self.hidden1, self.hidden2)
        copy_net.params = {k: v.copy() for k, v in self.params.items()}
        copy_net.obs_mean = self.obs_mean.copy()
        copy_net.obs_var = self.obs_var.copy()
        copy_net.obs_count = float(self.obs_count)
        copy_net.metadata = dict(self.metadata)
        return copy_net

    def forward(self, obs: np.ndarray) -> Tuple[np.ndarray, np.ndarray, Dict[str, np.ndarray]]:
        """Forward pass for single observation (D,) or batch (N, D)."""
        single = obs.ndim == 1
        x = obs[None, :].astype(np.float32) if single else obs.astype(np.float32)
        x = np.clip(x, -10.0, 10.0)

        z1 = x @ self.params["W1"] + self.params["b1"]
        h1 = np.tanh(z1)
        z2 = h1 @ self.params["W2"] + self.params["b2"]
        h2 = np.tanh(z2)

        logits = h2 @ self.params["W_pi"] + self.params["b_pi"]
        values = (h2 @ self.params["W_v"] + self.params["b_v"]).squeeze(-1)

        cache = {"x": x, "h1": h1, "h2": h2}
        if single:
            return logits[0], float(values[0]), cache
        return logits, values, cache

    def act(
        self,
        obs: np.ndarray,
        mask: Optional[np.ndarray] = None,
        deterministic: bool = False,
        temperature: float = 1.0,
        rng: Optional[np.random.Generator] = None,
        logit_bias: Optional[np.ndarray] = None,
    ) -> Tuple[int, float, float, np.ndarray]:
        """Select action given observation and legality mask. Returns (action, log_prob, value, probs)."""
        logits, value, _ = self.forward(obs)
        effective_logits = logits
        if logit_bias is not None:
            effective_logits = logits + np.asarray(logit_bias, dtype=np.float32)
        scaled_logits = effective_logits / max(1e-3, float(temperature))
        probs, _ = masked_log_softmax(scaled_logits, mask)

        if deterministic:
            action = int(np.argmax(probs))
        else:
            p64 = probs.astype(np.float64)
            p_sum = float(np.sum(p64))
            if p_sum <= 0.0 or not np.isfinite(p_sum):
                action = int(np.argmax(mask)) if mask is not None else 0
            else:
                p64 /= p_sum
                if rng is not None:
                    action = int(rng.choice(self.action_dim, p=p64))
                else:
                    action = int(np.random.choice(self.action_dim, p=p64))

        # Store un-temperatured base network log_prob for exact PPO ratio math
        _, raw_log_probs = masked_log_softmax(logits, mask)
        log_prob = float(raw_log_probs[action])
        return action, log_prob, float(value), probs

    def action_log_probs(
        self,
        obs: np.ndarray,
        actions: np.ndarray,
        masks: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Compute current policy log-probabilities for a batch of (obs, actions, masks)."""
        logits, _, _ = self.forward(obs)
        _, log_probs = masked_log_softmax(logits, masks)
        idx = np.arange(len(actions))
        return log_probs[idx, actions].astype(np.float32)

    def backward_from_heads(
        self,
        cache: Dict[str, np.ndarray],
        d_logits: np.ndarray,
        d_values: Optional[np.ndarray] = None,
    ) -> Dict[str, np.ndarray]:
        """Exact analytic backpropagation from output head gradients to all parameters."""
        x = cache["x"]
        h1 = cache["h1"]
        h2 = cache["h2"]

        grads: Dict[str, np.ndarray] = {}
        grads["W_pi"] = (h2.T @ d_logits).astype(np.float32)
        grads["b_pi"] = np.sum(d_logits, axis=0).astype(np.float32)
        d_h2 = d_logits @ self.params["W_pi"].T

        if d_values is not None:
            dv = d_values[:, None].astype(np.float32)
            grads["W_v"] = (h2.T @ dv).astype(np.float32)
            grads["b_v"] = np.sum(dv, axis=0).astype(np.float32)
            d_h2 = d_h2 + dv @ self.params["W_v"].T
        else:
            grads["W_v"] = np.zeros_like(self.params["W_v"])
            grads["b_v"] = np.zeros_like(self.params["b_v"])

        d_z2 = d_h2 * (1.0 - h2 * h2)
        grads["W2"] = (h1.T @ d_z2).astype(np.float32)
        grads["b2"] = np.sum(d_z2, axis=0).astype(np.float32)

        d_h1 = d_z2 @ self.params["W2"].T
        d_z1 = d_h1 * (1.0 - h1 * h1)
        grads["W1"] = (x.T @ d_z1).astype(np.float32)
        grads["b1"] = np.sum(d_z1, axis=0).astype(np.float32)
        return grads

    def save(self, path: str) -> None:
        """Atomically save weights & metadata to a `.npz` archive."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        payload = {k: v for k, v in self.params.items()}
        payload["obs_mean"] = self.obs_mean
        payload["obs_var"] = self.obs_var
        payload["obs_count"] = np.array([self.obs_count], dtype=np.float64)
        payload["arch"] = np.array([self.obs_dim, self.action_dim, self.hidden1, self.hidden2], dtype=np.int32)
        payload["metadata_json"] = np.array([json.dumps(self.metadata)], dtype=object)

        tmp_path = path + ".tmp.npz"
        np.savez_compressed(tmp_path, **payload)
        os.replace(tmp_path, path)

    @classmethod
    def load(cls, path: str, expected_obs_dim: Optional[int] = None, expected_action_dim: Optional[int] = None) -> "ActorCriticNet":
        """Load weights & metadata from `.npz`."""
        with np.load(path, allow_pickle=True) as data:
            arch = data["arch"]
            obs_dim, action_dim, h1, h2 = int(arch[0]), int(arch[1]), int(arch[2]), int(arch[3])
            if expected_obs_dim is not None and obs_dim != expected_obs_dim:
                raise ValueError(f"obs_dim mismatch: model={obs_dim}, expected={expected_obs_dim}")
            if expected_action_dim is not None and action_dim != expected_action_dim:
                raise ValueError(f"action_dim mismatch: model={action_dim}, expected={expected_action_dim}")
            net = cls(obs_dim, action_dim, h1, h2)
            for k in list(net.params.keys()):
                if k in data:
                    net.params[k] = data[k].astype(np.float32)
            if "obs_mean" in data:
                net.obs_mean = data["obs_mean"].astype(np.float32)
            if "obs_var" in data:
                net.obs_var = data["obs_var"].astype(np.float32)
            if "obs_count" in data:
                net.obs_count = float(data["obs_count"][0])
            if "metadata_json" in data:
                try:
                    meta = json.loads(str(data["metadata_json"][0]))
                    if isinstance(meta, dict):
                        net.metadata.update(meta)
                except Exception:
                    pass
        return net


def compute_gae(
    rewards: np.ndarray,
    values: np.ndarray,
    dones: np.ndarray,
    last_value: float = 0.0,
    gamma: float = 0.99,
    lam: float = 0.95,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute Generalized Advantage Estimation (GAE) returns and advantages."""
    n = len(rewards)
    advantages = np.zeros(n, dtype=np.float32)
    last_gae = 0.0
    for t in reversed(range(n)):
        next_non_terminal = 1.0 - float(dones[t])
        next_val = float(last_value) if t == n - 1 else float(values[t + 1])
        delta = float(rewards[t]) + gamma * next_val * next_non_terminal - float(values[t])
        last_gae = delta + gamma * lam * next_non_terminal * last_gae
        advantages[t] = last_gae
    returns = advantages + values.astype(np.float32)
    return advantages, returns


class PPOTrainer:
    """
    Proximal Policy Optimization (PPO-Clip) + Behavioral Cloning trainer for ActorCriticNet.
    """

    def __init__(
        self,
        net: ActorCriticNet,
        lr: float = 3e-4,
        clip_eps: float = 0.2,
        vf_coef: float = 0.5,
        ent_coef: float = 0.015,
        gamma: float = 0.99,
        gae_lambda: float = 0.95,
        weight_decay: float = 1e-5,
        max_grad_norm: float = 0.5,
    ):
        self.net = net
        self.clip_eps = float(clip_eps)
        self.vf_coef = float(vf_coef)
        self.ent_coef = float(ent_coef)
        self.gamma = float(gamma)
        self.gae_lambda = float(gae_lambda)
        self.opt = AdamOptimizer(
            param_names=list(net.params.keys()),
            shapes=net.shapes(),
            lr=lr,
            weight_decay=weight_decay,
            max_grad_norm=max_grad_norm,
        )

    def bc_update(
        self,
        obs: np.ndarray,
        actions: np.ndarray,
        masks: np.ndarray,
        returns: Optional[np.ndarray] = None,
        epochs: int = 4,
        batch_size: int = 128,
        lr: Optional[float] = None,
        label_smoothing: float = 0.03,
        class_balance: bool = True,
        rng: Optional[np.random.Generator] = None,
    ) -> Dict[str, float]:
        """Behavioral Cloning (supervised cross-entropy + optional value regression) warm-start."""
        n = len(obs)
        if n == 0:
            return {"bc_loss": 0.0, "bc_acc": 0.0}
        gen = rng if rng is not None else np.random.default_rng()
        action_weights = np.ones((self.net.action_dim,), dtype=np.float32)
        if class_balance and n > 0:
            act_all = actions.astype(np.int64)
            counts = np.bincount(act_all, minlength=self.net.action_dim).astype(np.float32)
            present = counts > 0.0
            n_present = int(np.sum(present))
            if n_present > 1:
                mean_cnt = float(n) / float(n_present)
                raw_w = np.ones((self.net.action_dim,), dtype=np.float32)
                raw_w[present] = np.sqrt(mean_cnt / counts[present])
                raw_w = np.clip(raw_w, 0.50, 3.50)
                mean_sample_w = float(np.mean(raw_w[act_all]))
                action_weights = (raw_w / max(mean_sample_w, 1e-6)).astype(np.float32)
        total_loss = 0.0
        total_acc = 0.0
        batches = 0
        idx = np.arange(n)

        for _ in range(max(1, epochs)):
            gen.shuffle(idx)
            for start in range(0, n, batch_size):
                b = idx[start : start + batch_size]
                bx = obs[b]
                ba = actions[b].astype(np.int64)
                bm = masks[b]
                bs = len(b)

                logits, values, cache = self.net.forward(bx)
                probs, log_probs = masked_log_softmax(logits, bm)

                # Smoothed targets over valid actions
                valid = (bm > 0.5).astype(np.float32)
                valid_cnt = np.maximum(np.sum(valid, axis=1, keepdims=True), 1.0)
                targets = (label_smoothing / valid_cnt) * valid
                targets[np.arange(bs), ba] += 1.0 - label_smoothing

                # Class-weighted cross-entropy loss and exact gradient wrt logits
                bw = action_weights[ba]
                w_sum = float(np.sum(bw)) + 1e-8
                per_sample_ce = -np.sum(targets * np.where(valid > 0.5, log_probs, 0.0), axis=1)
                ce_loss = float(np.sum(bw * per_sample_ce) / w_sum)
                d_logits = (((probs - targets) * valid) * (bw[:, None] / w_sum)).astype(np.float32)

                d_values = None
                if returns is not None:
                    br = returns[b].astype(np.float32)
                    diff = values - br
                    d_values = (self.vf_coef * 2.0 * diff / bs).astype(np.float32)

                grads = self.net.backward_from_heads(cache, d_logits, d_values)
                self.opt.step(self.net.params, grads, lr=lr)

                preds = np.argmax(probs, axis=1)
                total_acc += float(np.mean(preds == ba))
                total_loss += ce_loss
                batches += 1

        self.net.metadata["bc_updates"] = int(self.net.metadata.get("bc_updates", 0)) + batches
        return {
            "bc_loss": total_loss / max(1, batches),
            "bc_acc": total_acc / max(1, batches),
        }

    def ppo_update(
        self,
        obs: np.ndarray,
        actions: np.ndarray,
        old_log_probs: np.ndarray,
        returns: np.ndarray,
        advantages: np.ndarray,
        masks: np.ndarray,
        epochs: int = 4,
        batch_size: int = 128,
        lr: Optional[float] = None,
        target_kl: float = 0.03,
        rng: Optional[np.random.Generator] = None,
    ) -> Dict[str, float]:
        """Run PPO-Clip mini-batch epochs with exact policy, value, and entropy gradients."""
        n = len(obs)
        if n < 4:
            return {"pi_loss": 0.0, "vf_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0}

        gen = rng if rng is not None else np.random.default_rng()
        adv = advantages.astype(np.float32).copy()
        adv_std = float(np.std(adv))
        if adv_std > 1e-6:
            adv = (adv - float(np.mean(adv))) / (adv_std + 1e-8)

        idx = np.arange(n)
        sum_pi = 0.0
        sum_vf = 0.0
        sum_ent = 0.0
        sum_kl = 0.0
        batches = 0

        for _ in range(max(1, epochs)):
            gen.shuffle(idx)
            epoch_kls = []
            for start in range(0, n, batch_size):
                b = idx[start : start + batch_size]
                bs = len(b)
                if bs < 2:
                    continue

                bx = obs[b]
                ba = actions[b].astype(np.int64)
                bold_lp = old_log_probs[b].astype(np.float32)
                bret = returns[b].astype(np.float32)
                badv = adv[b].astype(np.float32)
                bm = masks[b]

                logits, values, cache = self.net.forward(bx)
                probs, log_probs = masked_log_softmax(logits, bm)
                valid = (bm > 0.5).astype(np.float32)

                new_lp = log_probs[np.arange(bs), ba]
                log_ratio = np.clip(new_lp - bold_lp, -10.0, 10.0)
                ratio = np.exp(log_ratio)

                surr1 = ratio * badv
                surr2 = np.clip(ratio, 1.0 - self.clip_eps, 1.0 + self.clip_eps) * badv
                pi_loss = -float(np.mean(np.minimum(surr1, surr2)))

                # Exact derivative of -min(ratio*A, clip(ratio)*A) wrt new_lp:
                # Active where unclipped term is smaller (or equal)
                unclipped_active = (
                    ((badv >= 0.0) & (ratio <= 1.0 + self.clip_eps))
                    | ((badv < 0.0) & (ratio >= 1.0 - self.clip_eps))
                ).astype(np.float32)
                d_new_lp = -(unclipped_active * ratio * badv) / bs  # (bs,)

                # d(new_lp_i) / d(logits_ij) = (1_{j==a_i} - probs_ij) * valid_ij
                one_hot = np.zeros_like(probs)
                one_hot[np.arange(bs), ba] = 1.0
                d_logits_pi = d_new_lp[:, None] * (one_hot - probs) * valid

                # Entropy H(p) = -sum_j p_j log p_j; we minimize (-ent_coef * H)
                # Exact gradient of -H wrt logits_j: p_j * (log p_j + H)
                safe_lp = np.where(valid > 0.5, log_probs, 0.0)
                ent_per_sample = -np.sum(probs * safe_lp, axis=1)  # (bs,)
                mean_ent = float(np.mean(ent_per_sample))
                d_logits_ent = (self.ent_coef / bs) * probs * (safe_lp + ent_per_sample[:, None]) * valid

                d_logits = (d_logits_pi + d_logits_ent).astype(np.float32)

                # Huber-like clipped value loss for stability
                v_diff = values - bret
                vf_loss = 0.5 * float(np.mean(v_diff * v_diff))
                d_values = (self.vf_coef * np.clip(v_diff, -5.0, 5.0) / bs).astype(np.float32)

                grads = self.net.backward_from_heads(cache, d_logits, d_values)
                self.opt.step(self.net.params, grads, lr=lr)

                approx_kl = float(np.mean((ratio - 1.0) - log_ratio))
                epoch_kls.append(approx_kl)
                sum_pi += pi_loss
                sum_vf += vf_loss
                sum_ent += mean_ent
                sum_kl += approx_kl
                batches += 1

            if target_kl > 0.0 and epoch_kls and float(np.mean(epoch_kls)) > 1.5 * target_kl:
                break

        self.net.metadata["ppo_updates"] = int(self.net.metadata.get("ppo_updates", 0)) + batches
        self.net.metadata["steps_trained"] = int(self.net.metadata.get("steps_trained", 0)) + n
        return {
            "pi_loss": sum_pi / max(1, batches),
            "vf_loss": sum_vf / max(1, batches),
            "entropy": sum_ent / max(1, batches),
            "approx_kl": sum_kl / max(1, batches),
        }


class ItemScorerNet:
    """
    Contextual neural network for ML counter-itemization.

    Predicts expected win-probability score in [0, 1] for adding a candidate item
    given (bot hero, opponent hero, opponent items, current partial build, candidate item).
    Trained with binary cross-entropy / MSE on real match outcomes + matchup supervision.
    """

    def __init__(
        self,
        feat_dim: int,
        hidden1: int = 96,
        hidden2: int = 64,
        lr: float = 1.5e-3,
        seed: Optional[int] = 42,
    ):
        self.feat_dim = int(feat_dim)
        self.hidden1 = int(hidden1)
        self.hidden2 = int(hidden2)
        rng = np.random.default_rng(seed)

        self.params: Dict[str, np.ndarray] = {
            "W1": _ortho_init(self.feat_dim, self.hidden1, gain=math.sqrt(2.0), rng=rng),
            "b1": np.zeros((self.hidden1,), dtype=np.float32),
            "W2": _ortho_init(self.hidden1, self.hidden2, gain=math.sqrt(2.0), rng=rng),
            "b2": np.zeros((self.hidden2,), dtype=np.float32),
            "W3": _ortho_init(self.hidden2, 1, gain=0.2, rng=rng),
            "b3": np.zeros((1,), dtype=np.float32),
        }
        self.opt = AdamOptimizer(
            param_names=list(self.params.keys()),
            shapes={k: v.shape for k, v in self.params.items()},
            lr=lr,
            weight_decay=1e-4,
            max_grad_norm=1.0,
        )
        self.metadata: Dict[str, float | int | str] = {
            "version": 1,
            "updates": 0,
            "real_matches_learned": 0,
        }

    def forward(self, x: np.ndarray) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
        single = x.ndim == 1
        bx = x[None, :].astype(np.float32) if single else x.astype(np.float32)
        bx = np.clip(bx, -10.0, 10.0)

        z1 = bx @ self.params["W1"] + self.params["b1"]
        h1 = np.tanh(z1)
        z2 = h1 @ self.params["W2"] + self.params["b2"]
        h2 = np.tanh(z2)
        raw = (h2 @ self.params["W3"] + self.params["b3"]).squeeze(-1)
        pred = 1.0 / (1.0 + np.exp(-np.clip(raw, -20.0, 20.0)))

        cache = {"x": bx, "h1": h1, "h2": h2, "pred": pred}
        if single:
            return float(pred[0]), cache
        return pred.astype(np.float32), cache

    def train_batch(
        self,
        x: np.ndarray,
        targets: np.ndarray,
        sample_weights: Optional[np.ndarray] = None,
        lr: Optional[float] = None,
    ) -> float:
        """One Adam step minimizing weighted binary cross-entropy loss."""
        if len(x) == 0:
            return 0.0
        bs = len(x)
        y = np.clip(targets.astype(np.float32), 0.01, 0.99)
        w = np.ones((bs,), dtype=np.float32) if sample_weights is None else sample_weights.astype(np.float32)
        w = w / max(1e-6, float(np.mean(w)))

        pred, cache = self.forward(x)
        p_clip = np.clip(pred, 1e-6, 1.0 - 1e-6)
        loss = -float(np.mean(w * (y * np.log(p_clip) + (1.0 - y) * np.log(1.0 - p_clip))))

        # Exact derivative of BCE(sigmoid(raw), y) wrt raw is (pred - y)
        d_raw = (w * (pred - y) / bs)[:, None].astype(np.float32)

        h2 = cache["h2"]
        h1 = cache["h1"]
        bx = cache["x"]

        grads: Dict[str, np.ndarray] = {}
        grads["W3"] = (h2.T @ d_raw).astype(np.float32)
        grads["b3"] = np.sum(d_raw, axis=0).astype(np.float32)

        d_h2 = d_raw @ self.params["W3"].T
        d_z2 = d_h2 * (1.0 - h2 * h2)
        grads["W2"] = (h1.T @ d_z2).astype(np.float32)
        grads["b2"] = np.sum(d_z2, axis=0).astype(np.float32)

        d_h1 = d_z2 @ self.params["W2"].T
        d_z1 = d_h1 * (1.0 - h1 * h1)
        grads["W1"] = (bx.T @ d_z1).astype(np.float32)
        grads["b1"] = np.sum(d_z1, axis=0).astype(np.float32)

        self.opt.step(self.params, grads, lr=lr)
        self.metadata["updates"] = int(self.metadata.get("updates", 0)) + 1
        return loss

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        payload = {k: v for k, v in self.params.items()}
        payload["arch"] = np.array([self.feat_dim, self.hidden1, self.hidden2], dtype=np.int32)
        payload["metadata_json"] = np.array([json.dumps(self.metadata)], dtype=object)
        tmp_path = path + ".tmp.npz"
        np.savez_compressed(tmp_path, **payload)
        os.replace(tmp_path, path)

    @classmethod
    def load(cls, path: str, expected_feat_dim: Optional[int] = None) -> "ItemScorerNet":
        with np.load(path, allow_pickle=True) as data:
            arch = data["arch"]
            fdim, h1, h2 = int(arch[0]), int(arch[1]), int(arch[2])
            if expected_feat_dim is not None and fdim != expected_feat_dim:
                raise ValueError(f"ItemScorerNet feat_dim mismatch: model={fdim}, expected={expected_feat_dim}")
            net = cls(fdim, h1, h2)
            for k in list(net.params.keys()):
                if k in data:
                    net.params[k] = data[k].astype(np.float32)
            if "metadata_json" in data:
                try:
                    meta = json.loads(str(data["metadata_json"][0]))
                    if isinstance(meta, dict):
                        net.metadata.update(meta)
                except Exception:
                    pass
        return net
