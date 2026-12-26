"""Ferramentas deterministicas para correcao de multiplos testes."""

import random
from collections.abc import Mapping, Sequence
from math import isfinite
from numbers import Real


def _validated_probability(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} deve ser numerico")
    result = float(value)
    if not isfinite(result) or not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} deve estar em [0,1]")
    return result


def holm_adjust(p_values: Mapping[str, Real]) -> dict[str, float]:
    """Retorna p-values ajustados pelo procedimento step-down de Holm.

    Controla o erro familiar sob dependencia arbitraria entre hipoteses,
    assumindo que os p-values individuais ja estejam validamente calibrados.
    """
    if not isinstance(p_values, Mapping) or not p_values:
        raise ValueError("p_values deve ser um mapeamento nao-vazio")
    normalized = {}
    for key, value in p_values.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError("identificador de hipotese invalido")
        name = key.strip()
        if name in normalized:
            raise ValueError(f"identificador duplicado: {name}")
        normalized[name] = _validated_probability(value, f"p_values[{name}]")

    ordered = sorted(normalized.items(), key=lambda item: (item[1], item[0]))
    count = len(ordered)
    adjusted = {}
    running_max = 0.0
    for rank, (name, probability) in enumerate(ordered):
        candidate = min(1.0, (count - rank) * probability)
        running_max = max(running_max, candidate)
        adjusted[name] = running_max
    return {name: adjusted[name] for name in normalized}


def circular_block_bootstrap_mean_pvalue(
    returns: Sequence,
    *,
    resamples: int = 2000,
    block_size: int = 2,
    seed: int = 42,
) -> float:
    """Teste unilateral exploratorio H0: media OOS <= 0.

    Reamostra blocos circulares da serie centralizada sob H0, preservando
    dependencia local aproximada. O resultado nao substitui inferencia
    robusta com amostras longas, regimes, custos e multiplos protocolos.
    """
    if isinstance(returns, (str, bytes)) or not isinstance(returns, Sequence):
        raise ValueError("returns deve ser uma sequencia")
    values = []
    for index, raw in enumerate(returns):
        if isinstance(raw, bool) or not isinstance(raw, Real):
            raise ValueError(f"returns[{index}] deve ser numerico")
        value = float(raw)
        if not isfinite(value):
            raise ValueError(f"returns[{index}] deve ser finito")
        values.append(value)
    if len(values) < 2:
        raise ValueError("sao necessarios ao menos dois retornos")
    if isinstance(resamples, bool) or not isinstance(resamples, int) or not 100 <= resamples <= 100_000:
        raise ValueError("resamples deve estar entre 100 e 100000")
    if isinstance(block_size, bool) or not isinstance(block_size, int) or not 1 <= block_size <= len(values):
        raise ValueError("block_size deve estar entre 1 e o numero de retornos")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed deve ser inteiro")

    observed = sum(values) / len(values)
    if observed <= 0:
        return 1.0
    centered = [value - observed for value in values]
    rng = random.Random(seed)
    exceedances = 0
    sample_count = len(values)
    for _ in range(resamples):
        sample = []
        while len(sample) < sample_count:
            start = rng.randrange(sample_count)
            take = min(block_size, sample_count - len(sample))
            sample.extend(centered[(start + offset) % sample_count] for offset in range(take))
        bootstrap_mean = sum(sample) / sample_count
        if bootstrap_mean >= observed:
            exceedances += 1
    return (exceedances + 1) / (resamples + 1)
