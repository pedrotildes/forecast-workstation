import json
import struct

import numpy as np

from app import scene3d

HEADER = {"version": 1, "model": "gfs", "run": "2026111112", "step": 0, "valid": "2026-11-11T12:00:00",
          "lats": [30.0, 30.5], "lons": [-10.0, -9.5, -9.0], "z": [0.0, 500.0], "sheets": [850]}


def test_roundtrip():
    rng = np.random.default_rng(1)
    a3 = rng.normal(0, 5, (2, 2, 3))
    a3[0, 1, 2] = np.nan
    arrays = {"tanom": a3, "msl": np.full((2, 3), 1004.5), "gh_850": rng.uniform(1300, 1500, (2, 3))}
    b = scene3d.encode_frame(HEADER, arrays)
    assert b[:4] == b"FW3D"
    n = struct.unpack("<I", b[4:8])[0]
    assert (8 + n) % 2 == 0
    head = json.loads(b[8:8 + n].decode())
    assert [f["name"] for f in head["fields"]] == ["tanom", "msl", "gh_850"]
    assert head["run"] == "2026111112" and head["sheets"] == [850]
    h2, out = scene3d.decode_frame(b)
    assert h2["fields"] == head["fields"]
    for name, a in arrays.items():
        f = next(x for x in head["fields"] if x["name"] == name)
        assert out[name].shape == a.shape and f["shape"] == list(a.shape)
        np.testing.assert_array_equal(np.isnan(out[name]), np.isnan(a))
        ok = ~np.isnan(a)
        assert np.abs(out[name][ok] - a[ok]).max() <= f["scale"] / 2 + 1e-9
    np.testing.assert_allclose(out["msl"], 1004.5)          # constant field
