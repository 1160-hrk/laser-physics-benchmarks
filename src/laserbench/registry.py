"""Case contracts; no numerical-library imports in the parent process."""
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from typing import Any, Callable


@dataclass(frozen=True)
class Case:
    id: str
    revision: int
    category: str
    profile: str
    algorithm: str
    precision: str
    backend: str
    parameters: dict[str, Any]
    prepare: Callable[[dict[str, Any]], Any]
    compute: Callable[[Any], Any]
    validate: Callable[[Any], dict[str, Any]]
    scored: bool = False
    timed_scope: str = "compute-v1"
    estimated_bytes: int = 0

    def metadata(self) -> dict[str, Any]:
        data = {k: getattr(self, k) for k in (
            "id", "revision", "category", "profile", "algorithm",
            "precision", "backend", "parameters", "scored", "timed_scope", "estimated_bytes"
        )}
        data["input_digest"] = sha256(json.dumps(
            self.parameters, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()).hexdigest()
        return data


def _prepare(p):
    return tuple(range(p["n"]))


def _compute(values):
    return sum(x * x for x in values)


def _validate(value):
    # Analytic sum of squares for the fixed 0..1023 input.
    n = 1024
    expected = (n - 1) * n * (2 * n - 1) // 6
    return {"passed": value == expected, "value": value, "expected": expected}


_CASES = (
    Case("SM01", 1, "infrastructure", "smoke", "sum-of-squares",
         "integer", "python", {"n": 1024}, _prepare, _compute, _validate),
)


def cases() -> tuple[Case, ...]:
    from .kernels import kernel_cases
    from .quantum_dynamics import quantum_cases
    from .optical_propagation import optical_cases
    from .parametric_optics import parametric_cases
    from .laser_dynamics import laser_cases
    from .quantum_chemistry import chemistry_cases
    return _CASES + kernel_cases() + quantum_cases() + optical_cases() + parametric_cases() + laser_cases() + chemistry_cases()


def get_case(case_id: str, profile: str, variant: int | None = None) -> Case:
    matches = [c for c in cases() if c.id == case_id and c.profile == profile]
    if len(matches) != 1:
        raise ValueError("Unknown or ambiguous case/profile")
    base = matches[0]
    if variant is None:
        return base
    if case_id not in ("QD01","QD02") or type(variant) is not int or not 0 <= variant < 64:
        raise ValueError("unsupported sweep variant")
    params = {**base.parameters,"sweep_variant":variant,
              "bandwidth":(1.0+0.25*(variant%8) if case_id=="QD01" else
                           base.parameters["bandwidth"]*(0.9+0.025*(variant%8))),
              "duration":base.parameters["duration"]*(0.8+0.05*(variant//8))}
    return replace(base,parameters=params,scored=False)
