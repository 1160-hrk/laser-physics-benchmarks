# Extended core calibration candidates

The Extended profile increases workload size without changing Smoke, Quick or Standard input identities. It contains all 16 existing non-chemistry scientific cases. These are **unscored candidate workloads**, not a frozen release profile. No hardware-specific resizing or tolerance relaxation is allowed. Larger chemistry workloads remain deferred until the memory/lifecycle investigation is complete. Parallel sweep profiles remain unchanged.

| ID | Standard size | Extended candidate size |
| --- | --- | --- |
| NM01 | 1536 x 1536, 3 products | 4096 x 4096, 3 products |
| NM02 | 1024 x 1024 | 4096 x 4096 |
| NM03 | 1,000,000 rows, 50 products | 4,000,000 rows, 50 products |
| NM04 | 262144 and 512 x 512, 10 round trips | 1048576 and 2048 x 2048, 10 round trips |
| NM05 | 8,000,000 elements, 20 iterations | 64,000,000 elements, 20 iterations |
| QD01 | 2048 complex states | 16384 complex states |
| QD02 | 1024 complex states | 4096 complex states (8192 real ODE variables) |
| QD03 | 192 x 192 density matrix | 768 x 768 density matrix |
| NL01 | 8192 points, 1200 steps | 32768 points, 2400 steps |
| NL02 | 8192 points, 1000 steps | 16384 points, 2000 steps (r2) |
| OP01 | 16384 conditions, 200 steps | 131072 conditions, 200 steps |
| OP02 | 4096 points, 80 steps | 16384 points, 160 steps |
| OP03 | 2048 points, 20 steps/pass, 300 passes | 8192 points, 40 steps/pass, 300 passes |
| LS01 | 1024 independent rate-equation systems | 8192 systems |
| LS02 | 4096 points, 3000 round trips | 16384 points, 3000 round trips |
| LS03 | 4096 points, 5000 round trips | 16384 points, 5000 round trips |

All cases use their existing algorithms, validation procedures and tolerances. Physical propagation intervals, cavity round-trip counts, time windows and coefficients are retained; discretization and/or ensemble/basis size change. The density matrix remains matrix-free with respect to the Liouvillian, but storage and operations on the density matrix itself scale as N squared. The synthetic TDSE chain is not a full molecular rovibrational model. Increasing resolution does not by itself demonstrate a more realistic physical model.

## NL02 revision 2 candidate

Initial Extended NL02 r1 (32768 points, 2000 steps) failed longitudinal refinement and both edge checks on native macOS and Windows. The r2 candidate reduces the temporal grid to 16384 points, keeping 2000 steps, all physical parameters, the algorithm and validation thresholds unchanged. The local independent reproduction using NumPy 2.3.5 and SciPy 1.17.0 yielded a relative field difference of 3.97e-8 between 2000 and 4000 steps, temporal edge fraction 4.20e-12, spectral edge fraction 2.46e-21. Comparing 8192 points/2000 steps to the 16384-point/4000-step field on the coarse grid gave 2.31e-4. These are exploratory numerical checks in a different software environment, not locked benchmark timings or proof of continuum convergence. The finer-grid instability mechanism remains unresolved. Recheck the actual registered case on both target machines before freezing Extended. Only Extended NL02 changes revision; Standard and other cases retain their identities.

## Opt-in calibration

Start with individual cases and one timed repetition, no warm-up, to verify full-size numerical validity and approximate cost (cold first compute; not the standard warmed timing policy).

    uv run --locked laserbench run --profile extended --case QD02 --threads 1 --repeats 1 --no-warmup --timeout 1800 --output results/extended-qd02-check.json
    uv run --locked laserbench run --profile extended --threads 1 --repeats 1 --no-warmup --timeout 1800 --output results/extended-check.json

The full command executes 16 cases sequentially. Preparation and validation can be substantial, especially for density matrices, refined optical propagation, and the independent rate-equation reference. Timeout applies to the whole case worker including setup and validation. The run command saves its summary after all selected cases return; use individual case files if interruption recovery matters. Do not launch extended tests concurrently. The usual half-available-RAM guard applies. Largest estimated per-case memory is 2.5 GiB (NM02); QD01 and QD02 use conservative minimum estimates of 256 and 512 MiB respectively. Estimates include approximations for work arrays; neither these values nor the guard are hard RSS limits. No measured peak RSS or runtime is implied.

After successful initial checks, use the same warmed policy on both machines (at least one timed repetition, preferably three as feasible). Compare only identical identities and repeat/warm-up/thread policies. Extended category and overall-core provisional indices require complete matching coverage against the 16-case registry; there is no extended overall-with-chemistry index. Existing calibration bundles and PS01/PS02 are unchanged.

CI exercises metadata, guards, dispatch and existing smoke-size algorithms. It intentionally does not run the full Extended cases. A full-size pass and runtime/memory review on actual computers are required before freezing any Extended profile.
