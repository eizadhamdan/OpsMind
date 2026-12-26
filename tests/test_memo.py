import numpy as np

from modules.memory.memo.model import ParametricMemory


def test_parametric_memory_learns_mapping(tmp_path):
    rng = np.random.default_rng(0)
    d, n = 16, 6
    mem = rng.normal(size=(n, d))
    mem /= np.linalg.norm(mem, axis=1, keepdims=True)
    Q = np.repeat(mem, 6, axis=0) + rng.normal(scale=0.3, size=(n * 6, d))
    y = np.repeat(np.arange(n), 6)
    pm = ParametricMemory.init(mem, [str(i) for i in range(n)]).fit(Q, y, epochs=150)
    assert pm.history[-1] < pm.history[0]
    assert (pm.predict_proba(Q).argmax(1) == y).mean() > 0.9
    pm.save(tmp_path / "m.npz")
    again = ParametricMemory.load(tmp_path / "m.npz")
    assert np.allclose(again.predict_proba(Q[:2]), pm.predict_proba(Q[:2]))
