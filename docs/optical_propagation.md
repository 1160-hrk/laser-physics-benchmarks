# Optical propagation: calibration preview

NL01 and NL02 are synthetic dimensionless envelope models, not fits to a specific laser or fiber. Time is normalized by input pulse width T0, distance by L_D=T0^2/|beta2|, amplitude by sqrt(1/(gamma L_D)); anomalous second-order dispersion and unit Kerr coefficient. The FFT uses exp(-i omega t), with derivative +i omega. The temporal domain is periodic, centered on zero, window 40, endpoint excluded.

| ID | Method | Quick | Standard |
| --- | --- | --- | --- |
| NL01 | Symmetric split-step Fourier | 2048 points, 400 steps, z=4 | 8192 points, 1200 steps, z=8 |
| NL02 | Fourth-order Runge–Kutta interaction picture (RK4IP) | 2048 points, 400 steps, z=1 | 8192 points, 1000 steps, z=2 |

## NL01: fundamental soliton

Equation: dA/dz = (i/2) d²A/dt² + i |A|² A. Initial A=sech(t). Exact solution A=sech(t) exp(i z/2). Apply half dispersion, full nonlinear phase, half dispersion (Strang splitting). Compare complex field without phase alignment and relative pulse energy; both errors must be <=3e-4. Check second-order longitudinal convergence in a separate test.

## NL02: GNLSE

Spectral linear generator D(omega)=i[-omega²/2-beta3 omega³/6]. Nonlinear term in time: i(1+i s0 d/dt) A[(1-f_R)|A|²+f_R(h_R*|A|²)]. The causal damped-sine response is h_R(t)=(tau1²+tau2²)/(tau1 tau2²) exp(-t/tau2) sin(t/tau1) for t>=0, zero otherwise; normalized on the discrete nonnegative lag grid. The convolution uses circular FFT with dt included. Inputs: A=2 sech(t), beta3=0.025, f_R=0.18, tau1=0.12, tau2=0.32, s0=0.025. These are synthetic dimensionless values; the Raman response is not a measured material spectrum.

Use midpoint-centered integrating factor and classical RK4 on the transformed nonlinear equation. With half-step linear propagator E, spectral field S, and nonlinear spectral RHS N, the stage increments are k1=h E N(S), k2=h N(E S+k1/2), k3=h N(E S+k2/2), k4=h N(E(E S+k3)). Update S'=E(E S+(k1+2k2+2k3)/6)+k4/6. No adaptive step sizes. All transforms and nonlinear stages are included in timed computation.

For each measured result, compare with the same temporal discretization and twice as many longitudinal steps (outside timing); relative complex-field difference <=3e-4. Require final temporal and spectral edge fractions <=1e-5 (outer 20% of half-window and Nyquist magnitude respectively). These are alias/wraparound indicators, not a proof of continuum convergence. No invariant is imposed incorrectly on Raman + shock pulse energy; record its ratio. Independent small-grid validation uses direct adaptive spectral DOP853, longitudinal refinement, NLSE reduction, direct discrete Raman convolution and a temporal-grid refinement test. The latter is intentionally a smoke-scale check, not a complete continuum-convergence study of standard sizes.

The damped sine response is a synthetic model; finite-grid quadrature, spectral aliasing, periodic boundaries and slowly varying envelope assumptions limit interpretation. No claim of experimentally realistic supercontinuum spectra.

## Execution

    laserbench run --profile quick --category nonlinear-optics --threads 1
    laserbench run --profile standard --category nonlinear-optics --threads 1

FFT workers are requested explicitly. The refined NL02 reference is deliberately untimed but increases end-to-end duration. Peak memory includes reference validation. All cases remain unscored until real-machine calibration. See [Extended](extended.md) for the larger NL01 workload and revised NL02 candidate, including the observed instability and remaining convergence checks. More advanced dispersion/propagation models remain deferred.
