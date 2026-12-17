import numpy as np
import pytest

from comfyui_wam2.dsp import echo, gain_db, sine


class TestSine:
    def test_shape_and_dtype(self):
        out = sine(440.0, 1.0, 8000, amplitude=0.5, channels=2)
        assert out.shape == (2, 8000)
        assert out.dtype == np.float32

    def test_amplitude(self):
        out = sine(100.0, 1.0, 8000, amplitude=0.25)
        assert np.max(np.abs(out)) == pytest.approx(0.25, abs=1e-3)

    def test_frequency_by_zero_crossings(self):
        freq, duration, sr = 123.0, 2.0, 16000
        out = sine(freq, duration, sr, amplitude=1.0)
        signs = np.signbit(out[0])
        crossings = int(np.count_nonzero(signs[1:] != signs[:-1]))
        # each cycle has 2 zero crossings
        assert crossings == pytest.approx(2 * freq * duration, abs=2)

    def test_validation(self):
        with pytest.raises(ValueError):
            sine(0.0, 1.0, 8000)
        with pytest.raises(ValueError):
            sine(440.0, 0.0, 8000)
        with pytest.raises(ValueError):
            sine(440.0, 1.0, 0)


def naive_echo(x, delay, feedback, mix):
    """Per-sample reference implementation of the echo model."""
    n = x.shape[-1]
    e = np.zeros(n)
    for i in range(delay, n):
        e[i] = x[i - delay] + feedback * e[i - delay]
    return (1.0 - mix) * x + mix * e


class TestEcho:
    def test_matches_naive_reference(self):
        rng = np.random.default_rng(7)
        x = rng.standard_normal((1, 1000)).astype(np.float32)
        out = echo(x, sample_rate=1000, delay_seconds=0.333, feedback=0.5, mix=0.4)
        ref = naive_echo(x[0], delay=333, feedback=0.5, mix=0.4)
        np.testing.assert_allclose(out[0], ref, atol=1e-4)

    def test_matches_naive_reference_partial_tail_block(self):
        # time length deliberately not a multiple of the delay
        rng = np.random.default_rng(8)
        x = rng.standard_normal((2, 500)).astype(np.float32)
        out = echo(x, sample_rate=1000, delay_seconds=0.1, feedback=0.7, mix=1.0)
        for c in range(2):
            ref = naive_echo(x[c], delay=100, feedback=0.7, mix=1.0)
            np.testing.assert_allclose(out[c], ref, atol=1e-4)

    def test_impulse_repeats_decay_by_feedback(self):
        x = np.zeros((1, 5000), dtype=np.float32)
        x[0, 0] = 1.0
        out = echo(x, sample_rate=1000, delay_seconds=0.1, feedback=0.5, mix=1.0)
        assert out[0, 100] == pytest.approx(1.0, abs=1e-5)  # first echo
        assert out[0, 200] == pytest.approx(0.5, abs=1e-5)  # second
        assert out[0, 300] == pytest.approx(0.25, abs=1e-5)  # third
        assert out[0, 0] == pytest.approx(0.0, abs=1e-6)  # mix=1 -> dry silent

    def test_dry_signal_untouched_at_mix_zero(self):
        rng = np.random.default_rng(9)
        x = rng.standard_normal((1, 300)).astype(np.float32)
        out = echo(x, sample_rate=1000, delay_seconds=0.05, feedback=0.5, mix=0.0)
        np.testing.assert_allclose(out, x, atol=1e-6)

    def test_feedback_clamped_stays_finite(self):
        x = np.ones((1, 4000), dtype=np.float32)
        out = echo(x, sample_rate=1000, delay_seconds=0.1, feedback=5.0, mix=1.0)
        assert np.all(np.isfinite(out))
        assert np.max(np.abs(out)) < 100.0

    def test_input_shape_validation(self):
        with pytest.raises(ValueError):
            echo(np.zeros(100), sample_rate=1000)
        with pytest.raises(ValueError):
            echo(np.zeros((1, 100)), sample_rate=1000, delay_seconds=0.0)


class TestLevel:
    def test_gain_db_scales_amplitude(self):
        x = np.full((2, 100), 0.5, dtype=np.float32)
        out = gain_db(x, 6.0206)  # ~ x2
        np.testing.assert_allclose(out, 1.0, atol=1e-3)

    def test_gain_db_rms_ratio(self):
        rng = np.random.default_rng(10)
        x = rng.standard_normal((1, 4000)).astype(np.float32)
        db = -12.0
        out = gain_db(x, db)
        ratio = np.sqrt(np.mean(out**2) / np.mean(x**2))
        assert ratio == pytest.approx(10 ** (db / 20), rel=1e-5)

    def test_zero_db_is_identity(self):
        x = np.array([[0.1, -0.2, 0.3]], dtype=np.float32)
        np.testing.assert_allclose(gain_db(x, 0.0), x)
