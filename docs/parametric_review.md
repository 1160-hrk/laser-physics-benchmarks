# Supplemental parametric optics reference review

Run `uv run --locked python scripts/review_parametric.py` from the locked environment with native-library thread counts set to one before Python imports NumPy/SciPy. The separate Linux CI workflow checks Standard OP01, OP02 and OP03 without timing or scoring.

- OP01: reconstruct all 16384 independent initial conditions, then integrate with adaptive DOP853 (rtol 1e-10 and 1e-11, atol 1e-12 and 1e-13). Compare complex fields to the fixed RK4 candidate.
- OP02: independently reconstruct the temporal grid, initial pulses and linear generator. Use a step-start interaction picture: with linear generator D, spectral nonlinear term N and transformed field v, integrate dv/ds = exp(-Ds) N(exp(Ds)v) with classical RK4 over each step, then transform back. This differs from the production Strang splitting. Compare the whole complex field and the signal/idler subspace separately, using two and four times the production step count.
- OP03: independently reconstruct the pump-reset, idler-reset and retained-signal cavity map, using the same interaction-picture reference on every pass. Compare the final complex signal and all 300 round-trip grid-summed signal energies. Use two and four times the production steps per pass.

For each case the original production validator must pass, every reference comparison must be finite, candidate agreement must meet the unchanged validation tolerance, and the coarse/fine reference difference must fit within one quarter of that tolerance for each reported metric. This supplemental budget is not a rigorous error bound. No phase alignment, stopping-rule change or tolerance relaxation is used.

Analytic small tests cover the undepleted CW limit, linear dispersive pump propagation, pump-depleted CW reduction and the zero-pump cavity boundary loss and phase. The tests do not establish experimental realism, continuum/grid convergence, or the pulsed OPO threshold. The original per-pass balance and edge gates remain in the production validator. No official score, baseline or release approval follows from this check.
