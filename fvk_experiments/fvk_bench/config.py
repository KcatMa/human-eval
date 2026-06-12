"""YAML config -> validated dataclasses for the HumanEval arms.

One config per (dataset x model x arm). The arm is the `tag` (baseline /
review-control / fvk-replicate); the prompt template it injects is
`prompt.template`. Pair-compare arms within the same (dataset, model).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

EXP_ROOT = Path(__file__).resolve().parent.parent  # fvk_experiments/
REPO_ROOT = EXP_ROOT.parent                        # human-eval checkout

ARMS = ("baseline", "review-control", "fvk-replicate")
PROVIDERS = ("anthropic", "deepseek")


def resolve_path(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else EXP_ROOT / p


@dataclass
class DatasetCfg:
    name: str = "humaneval"               # or "humaneval-plus"
    task_ids: list[str] = field(default_factory=list)


@dataclass
class ModelCfg:
    provider: str = "anthropic"           # "anthropic" | "deepseek"
    # `claude --model` value for the anthropic arm; a label for the deepseek arm
    # (the real model id comes from .env.local FVK_DS_MODEL).
    name: str = "claude-opus-4-6"
    max_turns: int = 40
    session_timeout_s: int = 900


@dataclass
class InferenceCfg:
    n_samples: int = 10                   # samples per task (pass@1 estimate)
    max_workers: int = 4                  # concurrent agent sessions


@dataclass
class PromptCfg:
    template: str = "prompts/agentic/baseline.md"


@dataclass
class Config:
    run_name: str
    tag: str
    dataset: DatasetCfg
    model: ModelCfg
    inference: InferenceCfg
    prompt: PromptCfg
    source_path: Path | None = None

    def template_path(self) -> Path:
        return resolve_path(self.prompt.template)

    def template_sha(self) -> str:
        return hashlib.sha256(self.template_path().read_bytes()).hexdigest()

    def model_label(self) -> str:
        return f"{self.model.provider}-{self.model.name}__{self.tag}"


def _build(cls, d: dict):
    fields = set(cls.__dataclass_fields__)
    unknown = set(d) - fields
    if unknown:
        raise ValueError(f"Unknown {cls.__name__} keys: {sorted(unknown)}")
    return cls(**d)


def load_config(path: str | Path) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text())
    cfg = Config(
        run_name=raw["run_name"],
        tag=raw["tag"],
        dataset=_build(DatasetCfg, raw.get("dataset", {})),
        model=_build(ModelCfg, raw.get("model", {})),
        inference=_build(InferenceCfg, raw.get("inference", {})),
        prompt=_build(PromptCfg, raw.get("prompt", {})),
        source_path=path.resolve(),
    )
    validate(cfg)
    return cfg


def validate(cfg: Config) -> None:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", cfg.run_name):
        raise ValueError("run_name must be filesystem-safe: [A-Za-z0-9._-]+")
    if cfg.tag not in ARMS:
        raise ValueError(f"tag must be one of {ARMS}, got {cfg.tag!r}")
    if cfg.model.provider not in PROVIDERS:
        raise ValueError(f"model.provider must be one of {PROVIDERS}")
    if not cfg.dataset.task_ids:
        raise ValueError("dataset.task_ids must be a non-empty pinned list")
    if cfg.inference.n_samples <= 0:
        raise ValueError("inference.n_samples must be positive")
    if not cfg.template_path().exists():
        raise FileNotFoundError(f"prompt template not found: {cfg.prompt.template}")
