# Parametric optics: calibration preview

These are dimensionless, phase-matched, photon-flux-normalized three-wave models (no material-specific parameters). The pump, signal and idler obey dp/dz=i s i, ds/dz=i p i*, di/dz=i p s*, where the first i in each RHS is the imaginary unit and the field denoted i is the idler. Coupling coefficient is normalized to one. The invariants are |p|²+|s|² and |p|²+|i|²; energy balance follows when physical frequencies satisfy omega_p=omega_s+omega_i. The model includes pump depletion but no explicit phase mismatch, transverse diffraction, quantum noise, or carrier-resolved propagation.

| ID | Workload | Quick | Standard |
| --- | --- | --- | --- |
| OP01 | Vectorized CW mixing, RK4 | 2048 independent conditions, 150 steps | 16384 conditions, 200 steps |
| OP02 | Pulsed OPA, Strang splitting + RK4 | 1024 points, 40 steps | 4096 points, 80 steps |
| OP03 | Singly resonant synchronously pumped OPO | 512 points, 12 steps/pass, 120 round trips | 2048 points, 20 steps/pass, 300 round trips |

## OP01
Initial pump, signal and idler vary deterministically across the ensemble. Compare full output with step-halved RK4 and check both Manley–Rowe invariants individually per sample and in aggregate (1e-6 threshold). Tests check the undepleted-pump cosh/sinh limit and fourth-order longitudinal convergence against an adaptive DOP853 integration.

## OP02
Use a periodic centered time window of 24, Gaussian pump with peak 1.5 and width parameter 3, sech signal seed 0.2, zero idler. Length 0.7. Linear propagation is -v_j dA_j/dt + i beta_j d²A_j/dt²/2, FFT convention exp(-i omega t). Dimensionless walk-off (0,0.06,-0.08) and dispersion (0.02,-0.015,0.025) for pump/signal/idler. Symmetric half-linear/full-RK4/half-linear step. Validate field and generated signal/idler versus double-step-count reference (3e-4 relative threshold), integrated Manley–Rowe balance (1e-5), and temporal edge fraction (1e-5). Test longitudinal second-order refinement separately.

## OP03
At each crystal pass inject a fresh Gaussian pump (peak 0.9), retain the circulating signal, reset idler to zero. Start from a deterministic sech signal seed of amplitude 0.02. The crystal model is OP02. The signal-only cavity map in Fourier space multiplies by r exp(i(delta-omega delay)), with amplitude retention r=0.9, phase detuning delta=0.01 and delay 0.005. Pump and idler exit each pass; the signal boundary loss is 1-r² in photon number. No injected signal after initialization. No claim of spontaneous start from vacuum or a doubly resonant OPO.

In the CW undepleted-pump, no walk-off or dispersion limit, signal amplitude gain per pass is r cosh(p L), with threshold p_th=arccosh(1/r)/L. Test both sides and a separate CW saturation case. The pulsed model threshold is not in general given by this formula. Record fixed-length build-up history and compare final complex field and whole history with a double-step-count reference (2% threshold); check per-pass crystal balance (1e-5), signal boundary balance (1e-10), temporal edge fraction (1e-5). The last ten round-trip range is a diagnostic, not a requirement of steady state. History energy is grid-summed photon flux, not physical joules.

The timed OPO includes the per-pass balance diagnostics and fixed-length history recording; the external refinement is outside timing. No early convergence stopping. This tests deterministic build-up, not a guarantee of stable mode-locking, pulse convergence, or continuum convergence. All profiles are unscored candidates until calibration. FFT worker counts requested explicitly. Actual crystal coefficients, phase mismatch, detailed group-delay tuning and broadband carrier effects are deferred.

    laserbench run --profile quick --category parametric-optics --threads 1
    laserbench run --profile standard --category parametric-optics --threads 1

See [supplemental reference review](parametric_review.md) for untimed full-size independent numerical comparisons.
