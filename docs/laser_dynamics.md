# Laser dynamics: calibration preview

Synthetic, dimensionless models. These are benchmarks of numerical workloads, not experimentally calibrated laser designs. LS01 addresses rate equations; LS02/LS03 address field-resolved round-trip maps. The models are deliberately different, and intensity modulation alone is not evidence of Q-switching or mode locking.

| ID | Quick | Standard |
| --- | --- | --- |
| LS01 | 128 rate-equation conditions, 361 observations | 1024 conditions, 361 observations |
| LS02 | 1024 temporal points, 800 round trips | 4096 points, 3000 round trips |
| LS03 | 1024 temporal points, 800 round trips | 4096 points, 5000 round trips |

## LS01: relaxation oscillations and active Q-switching

S is normalized intracavity photon number; G is normalized intensity gain rate. dS/dt=(G-l(t))S; dG/dt=(G_p-G)/tau_g-G S. Pump values span 0.75 to 0.85, tau_g=30, low loss l=0.2. Half the conditions start near the above-threshold CW equilibrium; half start with seed S=1e-6 and G=G_p under high loss. Active Q-switching decreases loss smoothly from 1.1 to 0.2 with logistic midpoint 30 and width 0.4. The low-loss equilibrium is G=l, S=(G_p/l-1)/tau_g. Linearization gives [[0,S],[-l,-1/tau_g-S]], with damped complex eigenvalues for selected parameters. The active pulse releases stored gain after loss reduction. No passive Q-switch absorber rate equation or spontaneous-emission model in LS01.

LS01 revision 2: integrate log(S) and G with DOP853 over t=0..180, rtol=1e-8 and atol=1e-10, fixed observation grid; reconstruct S=exp(log(S)). The log-coordinate equation is d log(S)/dt=G-l(t), valid for positive initial seeds. Revision 1 failed CI because absolute tolerance was comparable to the minimum photon population and distorted pulse build-up. Keep the accuracy gate unchanged. Validate each trajectory against an independent physical-coordinate RK45 integration (rtol=1e-10, atol_S=1e-18, atol_G=1e-12; relative L2 error <=1e-5), nonnegative states, active peak >2 times its CW equilibrium and CW final photon number within 1%. This is not a claim of periodic self-Q-switching.

## LS02: fast-absorber cavity map

Time window 40 with periodic FFT convention exp(-i omega t), normalized pulse energy E=dt sum |A|². Start with 0.08 sech(t). Each pass:
1. Uniform amplitude gain exp(g/2), g=g0/(1+E/Eg).
2. Gaussian amplitude filter exp(-omega²/(2 Omega²)) and dispersion exp(-i D omega²/2).
3. Kerr phase exp(i k |A|²).
4. Fast saturable absorber and fixed loss exp[-(l+q0/(1+|A|²/Is))/2].

Parameters: g0=.75, Eg=2, q0=.35, l=.12, Is=.15, Omega=3, D=.05, k=.1. Coefficients are log-intensity gain/loss; D and k follow the stated sign convention. This is a lumped dissipative map, not distributed propagation or a microscopic SESAM model.

## LS03: dynamic gain/absorption and noise-seeded build-up

Use the same filter, dispersion, Kerr and fast intensity saturation; start from deterministic band-limited complex noise with modes -16..16 and seed 123, RMS scale 1e-4 in expectation. No subsequent noise injection. The same Fourier coefficients are used at every temporal resolution. Dynamic log-intensity gain g and absorber modulation depth q start at their unsaturated values. Use g for the uniform gain, q for the fast saturable loss. After each round trip update a lumped reservoir x by

    x_next = x0 + (x exp(-E_in/E_sat) - x0) exp(-T_R/tau).

For gain use input pulse energy, E_sat=2 and T_R/tau_g=.15; for absorption use filtered pre-absorber energy, E_sat=4 and T_R/tau_q=1. This is a phenomenological slow recovery of the fast-absorber modulation depth, not a resolved intra-pulse carrier population or energy-conserving Maxwell–Bloch model. It cannot establish SESAM recovery kinetics or Q-switched mode locking of a particular device. Gain depletion uses incident energy, not an exact extracted-energy balance.

## Validation and timing

The full fixed round-trip count is timed, including per-pass diagnostic energy checks/history recording; no early stopping. Outside timing, run at twice the temporal resolution using identical seed and parameters. Compare final complex field after global phase alignment, energy histories and reservoir states (2% threshold, absolute for reservoir variables). Require finite fields, nonnegative bounded reservoirs, passive filter/absorber energy not increasing (1e-10 normalized violation), final energy >1e-3, peak-to-mean intensity >5, one significant local intensity maximum (>30% of global peak), final 20-round-trip energy range <2%, and spectral edge fraction <1e-5. These are predefined operational tests of a stationary single-pulse regime, not a proof of phase-locking stability against arbitrary perturbations. A cyclic time shift is not fitted; the deterministic grid seed fixes the starting field. Independent tests check a linear single-mode limit, reservoir recovery, CW equilibrium/Jacobian, noise consistency and corrupted outputs. Standard-size calibration remains required.

    laserbench run --profile quick --category laser-dynamics --threads 1
    laserbench run --profile standard --category laser-dynamics --threads 1

All cases are unscored candidates. The finer-grid reference adds untimed end-to-end runtime. Full rate-equation passive Q-switching, distributed gain and absorber dynamics, Maxwell–Bloch, KLM and Q-switched mode-locking remain possible extensions.

See [supplemental reference review](laser_review.md) for untimed Standard-size checks of rates and discrete cavity maps.
