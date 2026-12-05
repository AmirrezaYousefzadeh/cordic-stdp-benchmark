# Unit settings and errors per role (model/unit_table.py)

Errors in output LSBs over the role's input domain (model/sizing.py). max = against the exactly rounded value; bias = mean signed error against the real value; bias 2 tau = the same over n c <= 2. The shift-decay trace is compared with its own decay (1 - 2^-k)^t (time constant 31.5 steps for k = 5).

## r1: timing kernel: n = time steps since the last trace update, tau = 32 steps

| Fo | method | setting | max | bias | bias 2 tau | rms | work per evaluation |
|---|---|---|---|---|---|---|---|
| 2 | B1 table |  | 0 | -0.025 | +0.078 | 0.314 | 67 non-zero entries x 3 bit; input 7 bit |
| 2 | C1 CORDIC (smallest) | cordic:guard=1,iters=1 | 1 | +0.109 | +0.154 | 0.522 | 1 iterations, W = 3 |
| 2 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.087 | +0.231 | 0.366 | 6 iterations, W = 5 |
| 2 | C2 recoding CORDIC (smallest) | recode:guard=0,stop_bits=2 | 1 | +0.064 | +0.062 | 0.362 | 0.69 steps on average, 1 at most, W = 2 |
| 2 | C3 constants, full | bitprod:guard=0 | 1 | -0.291 | -0.369 | 0.566 | 7 constants, W = 2 |
| 2 | C3 constants, fewest terms | bitprod:guard=0,csd_terms=1 | 1 | +0.064 | +0.001 | 0.580 | 7 constants of 1 terms, W = 2 |
| 2 | C3 constants, 2 terms | bitprod:guard=0,csd_terms=2 | 1 | -0.291 | -0.369 | 0.566 | 7 constants of 2 terms |
| 2 | C3 constants, 3 terms | bitprod:guard=0,csd_terms=3 | 1 | -0.291 | -0.369 | 0.566 | 7 constants of 3 terms |
| 2 | B4 base-2 with table | pow2:guard=0,frac_bits=1 | 1 | +0.142 | +0.216 | 0.364 | 2 entries, W = 2 |
| 2 | 2^x substitution | pow2sub | 1 | +0.475 | +0.416 | 0.549 | another function: time constant longer by 1/ln 2 |
| 3 | B1 table |  | 0 | -0.028 | -0.014 | 0.309 | 89 non-zero entries x 4 bit; input 7 bit |
| 3 | C1 CORDIC (smallest) | cordic:guard=1,iters=3 | 1 | +0.088 | +0.186 | 0.480 | 3 iterations, W = 4 |
| 3 | C1 CORDIC (default) | cordic:guard=3 | 1 | -0.028 | -0.014 | 0.316 | 7 iterations, W = 6 |
| 3 | C2 recoding CORDIC (smallest) | recode:guard=0,stop_bits=3 | 1 | +0.106 | +0.078 | 0.382 | 1.16 steps on average, 2 at most, W = 3 |
| 3 | C3 constants, full | bitprod:guard=0 | 1 | -0.323 | -0.199 | 0.489 | 7 constants, W = 3 |
| 3 | C3 constants, fewest terms | bitprod:guard=0,csd_terms=2 | 1 | -0.323 | -0.199 | 0.489 | 7 constants of 2 terms, W = 3 |
| 3 | C3 constants, 2 terms | bitprod:guard=0,csd_terms=2 | 1 | -0.323 | -0.199 | 0.489 | 7 constants of 2 terms |
| 3 | C3 constants, 3 terms | bitprod:guard=0,csd_terms=3 | 1 | -0.323 | -0.199 | 0.489 | 7 constants of 3 terms |
| 3 | B4 base-2 with table | pow2:guard=0,frac_bits=1 | 1 | +0.150 | +0.201 | 0.425 | 2 entries, W = 3 |
| 3 | 2^x substitution | pow2sub | 2 | +0.793 | +0.848 | 0.871 | another function: time constant longer by 1/ln 2 |
| 4 | B1 table |  | 0 | -0.025 | +0.003 | 0.305 | 111 non-zero entries x 5 bit; input 8 bit |
| 4 | C1 CORDIC (smallest) | cordic:guard=2,iters=5 | 1 | +0.019 | +0.095 | 0.364 | 5 iterations, W = 6 |
| 4 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.027 | +0.095 | 0.319 | 8 iterations, W = 7 |
| 4 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=4 | 1 | -0.033 | -0.013 | 0.331 | 1.38 steps on average, 3 at most, W = 5 |
| 4 | C3 constants, full | bitprod:guard=0 | 1 | -0.462 | -0.397 | 0.595 | 8 constants, W = 4 |
| 4 | C3 constants, fewest terms | bitprod:guard=0,csd_terms=2 | 1 | -0.462 | -0.397 | 0.595 | 8 constants of 2 terms, W = 4 |
| 4 | C3 constants, 2 terms | bitprod:guard=0,csd_terms=2 | 1 | -0.462 | -0.397 | 0.595 | 8 constants of 2 terms |
| 4 | C3 constants, 3 terms | bitprod:guard=0,csd_terms=3 | 1 | -0.462 | -0.397 | 0.595 | 8 constants of 3 terms |
| 4 | B4 base-2 with table | pow2:guard=0,frac_bits=3 | 1 | +0.049 | +0.110 | 0.371 | 8 entries, W = 4 |
| 4 | 2^x substitution | pow2sub | 3 | +1.434 | +1.726 | 1.562 | another function: time constant longer by 1/ln 2 |
| 6 | B1 table |  | 0 | -0.036 | -0.035 | 0.301 | 156 non-zero entries x 7 bit; input 8 bit |
| 6 | C1 CORDIC (smallest) | cordic:guard=3,iters=6 | 1 | -0.030 | +0.011 | 0.412 | 6 iterations, W = 9 |
| 6 | C1 CORDIC (default) | cordic:guard=3 | 1 | -0.002 | +0.026 | 0.307 | 10 iterations, W = 9 |
| 6 | C2 recoding CORDIC (smallest) | recode:guard=0,stop_bits=6 | 1 | -0.181 | -0.359 | 0.419 | 2.15 steps on average, 4 at most, W = 6 |
| 6 | C3 constants, full | bitprod:guard=0 | 1 | -0.483 | -0.482 | 0.597 | 8 constants, W = 6 |
| 6 | C3 constants, fewest terms | bitprod:guard=0,csd_terms=3 | 1 | -0.483 | -0.482 | 0.597 | 8 constants of 3 terms, W = 6 |
| 6 | C3 constants, 2 terms | bitprod:guard=0,csd_terms=2 | 3 | -0.544 | -0.620 | 0.793 | 8 constants of 2 terms |
| 6 | C3 constants, 3 terms | bitprod:guard=0,csd_terms=3 | 1 | -0.483 | -0.482 | 0.597 | 8 constants of 3 terms |
| 6 | B4 base-2 with table | pow2:guard=0,frac_bits=4 | 1 | +0.014 | +0.057 | 0.381 | 16 entries, W = 6 |
| 6 | 2^x substitution | pow2sub | 9 | +4.752 | +6.857 | 5.394 | another function: time constant longer by 1/ln 2 |
| 8 | B1 table |  | 0 | -0.013 | -0.019 | 0.299 | 200 non-zero entries x 9 bit; input 8 bit |
| 8 | C1 CORDIC (smallest) | cordic:guard=2,iters=7 | 1 | -0.062 | -0.157 | 0.440 | 7 iterations, W = 10 |
| 8 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.023 | +0.089 | 0.309 | 12 iterations, W = 11 |
| 8 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=8 | 1 | -0.013 | -0.034 | 0.320 | 2.70 steps on average, 4 at most, W = 9 |
| 8 | C3 constants, full | bitprod:guard=1 | 1 | -0.120 | -0.111 | 0.342 | 8 constants, W = 9 |
| 8 | C3 constants, fewest terms | bitprod:guard=1,csd_terms=3 | 1 | -0.013 | +0.212 | 0.391 | 8 constants of 3 terms, W = 9 |
| 8 | C3 constants, 2 terms | bitprod:guard=1,csd_terms=2 | 8 | -0.309 | -0.588 | 1.782 | 8 constants of 2 terms |
| 8 | C3 constants, 3 terms | bitprod:guard=1,csd_terms=3 | 1 | -0.013 | +0.212 | 0.391 | 8 constants of 3 terms |
| 8 | B4 base-2 with table | pow2:guard=0,frac_bits=6 | 1 | +0.059 | +0.181 | 0.394 | 64 entries, W = 8 |
| 8 | 2^x substitution | pow2sub | 35 | +15.866 | +27.658 | 19.417 | another function: time constant longer by 1/ln 2 |
| 10 | B1 table |  | 0 | -0.034 | -0.030 | 0.297 | 244 non-zero entries x 11 bit; input 9 bit |
| 10 | C1 CORDIC (smallest) | cordic:guard=2,iters=11 | 1 | -0.034 | -0.014 | 0.335 | 11 iterations, W = 12 |
| 10 | C1 CORDIC (default) | cordic:guard=3 | 1 | -0.026 | +0.016 | 0.306 | 14 iterations, W = 13 |
| 10 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=10 | 1 | -0.101 | -0.322 | 0.382 | 3.25 steps on average, 5 at most, W = 11 |
| 10 | C3 constants, full | bitprod:guard=1 | 1 | -0.078 | -0.214 | 0.343 | 9 constants, W = 11 |
| 10 | C3 constants, fewest terms | bitprod:guard=3,csd_terms=4 | 1 | +0.078 | +0.386 | 0.380 | 9 constants of 4 terms, W = 13 |
| 10 | C3 constants, 2 terms | bitprod:guard=1,csd_terms=2 | 32 | -0.724 | -2.199 | 6.445 | 9 constants of 2 terms |
| 10 | C3 constants, 3 terms | bitprod:guard=1,csd_terms=3 | 4 | +0.276 | +1.109 | 0.913 | 9 constants of 3 terms |
| 10 | B4 base-2 with table | pow2:guard=0,frac_bits=8 | 1 | +0.022 | +0.078 | 0.381 | 256 entries, W = 10 |
| 10 | 2^x substitution | pow2sub | 138 | +53.623 | +110.493 | 70.879 | another function: time constant longer by 1/ln 2 |
| 12 | B1 table |  | 0 | -0.003 | +0.050 | 0.298 | 289 non-zero entries x 13 bit; input 9 bit |
| 12 | C1 CORDIC (smallest) | cordic:guard=3,iters=13 | 1 | +0.004 | +0.081 | 0.321 | 13 iterations, W = 15 |
| 12 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.007 | +0.081 | 0.306 | 16 iterations, W = 15 |
| 12 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=12 | 1 | -0.093 | -0.273 | 0.370 | 4.03 steps on average, 6 at most, W = 13 |
| 12 | C3 constants, full | bitprod:guard=1 | 1 | +0.016 | +0.081 | 0.307 | 9 constants, W = 13 |
| 12 | C3 constants, fewest terms | bitprod:guard=1,csd_terms=5 | 1 | -0.016 | -0.057 | 0.328 | 9 constants of 5 terms, W = 13 |
| 12 | C3 constants, 2 terms | bitprod:guard=1,csd_terms=2 | 127 | -3.317 | -8.826 | 23.888 | 9 constants of 2 terms |
| 12 | C3 constants, 3 terms | bitprod:guard=1,csd_terms=3 | 15 | +1.064 | +4.912 | 3.364 | 9 constants of 3 terms |
| 12 | B4 base-2 with table | pow2:guard=0,frac_bits=11 | 1 | +0.023 | +0.158 | 0.315 | 2048 entries, W = 12 |
| 12 | 2^x substitution | pow2sub | 549 | +185.282 | +441.835 | 262.737 | another function: time constant longer by 1/ln 2 |
| 4 | B2 shift decay (floor) | k=5, guard=5 | 1 | +0.430 | +0.306 | 0.526 | one subtraction per time step, register 9 fraction bits |
| 4 | B2 shift decay (round) | k=5, guard=5 | 1 | -0.059 | -0.011 | 0.308 | one subtraction per time step, register 9 fraction bits |
| 4 | B2 shift decay (ceil) | k=5, guard=5 | 1 | -0.311 | -0.218 | 0.432 | one subtraction per time step, register 9 fraction bits |
| 8 | B2 shift decay (floor) | k=5, guard=5 | 1 | +0.461 | +0.309 | 0.551 | one subtraction per time step, register 13 fraction bits |
| 8 | B2 shift decay (round) | k=5, guard=5 | 1 | -0.036 | +0.008 | 0.308 | one subtraction per time step, register 13 fraction bits |
| 8 | B2 shift decay (ceil) | k=5, guard=5 | 1 | -0.413 | -0.310 | 0.501 | one subtraction per time step, register 13 fraction bits |
| 12 | B2 shift decay (floor) | k=5, guard=5 | 1 | +0.434 | +0.297 | 0.528 | one subtraction per time step, register 17 fraction bits |
| 12 | B2 shift decay (round) | k=5, guard=5 | 1 | -0.027 | +0.027 | 0.291 | one subtraction per time step, register 17 fraction bits |
| 12 | B2 shift decay (ceil) | k=5, guard=5 | 1 | -0.421 | -0.148 | 0.533 | one subtraction per time step, register 17 fraction bits |

## r2: weight dependence: n = weight code 0..256, beta = 0.25 (Wu et al. 2021)

| Fo | method | setting | max | bias | bias 2 tau | rms | work per evaluation |
|---|---|---|---|---|---|---|---|
| 2 | B1 table |  | 0 | -0.006 | -0.006 | 0.307 | 257 non-zero entries x 3 bit; input 9 bit |
| 2 | C1 CORDIC (smallest) | cordic:guard=0,iters=1 | 1 | -0.041 | -0.041 | 0.309 | 1 iterations, W = 2 |
| 2 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.461 | +0.461 | 0.527 | 6 iterations, W = 5 |
| 2 | C2 recoding CORDIC (smallest) | recode:guard=0,stop_bits=2 | 1 | -0.041 | -0.041 | 0.309 | 0.50 steps on average, 1 at most, W = 2 |
| 2 | C3 constants, full | bitprod:guard=0 | 1 | +0.457 | +0.457 | 0.524 | 9 constants, W = 2 |
| 2 | C3 constants, fewest terms | bitprod:guard=0,csd_terms=1 | 1 | +0.461 | +0.461 | 0.527 | 9 constants of 1 terms, W = 2 |
| 2 | C3 constants, 2 terms | bitprod:guard=0,csd_terms=2 | 1 | +0.457 | +0.457 | 0.524 | 9 constants of 2 terms |
| 2 | C3 constants, 3 terms | bitprod:guard=0,csd_terms=3 | 1 | +0.457 | +0.457 | 0.524 | 9 constants of 3 terms |
| 4 | B1 table |  | 0 | +0.026 | +0.026 | 0.292 | 257 non-zero entries x 5 bit; input 9 bit |
| 4 | C1 CORDIC (smallest) | cordic:guard=2,iters=5 | 1 | +0.271 | +0.271 | 0.643 | 5 iterations, W = 6 |
| 4 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.104 | +0.104 | 0.310 | 8 iterations, W = 7 |
| 4 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=4 | 1 | +0.026 | +0.026 | 0.353 | 0.94 steps on average, 2 at most, W = 5 |
| 4 | C3 constants, full | bitprod:guard=0 | 1 | +0.333 | +0.333 | 0.443 | 9 constants, W = 4 |
| 4 | C3 constants, fewest terms | bitprod:guard=0,csd_terms=2 | 1 | +0.333 | +0.333 | 0.443 | 9 constants of 2 terms, W = 4 |
| 4 | C3 constants, 2 terms | bitprod:guard=0,csd_terms=2 | 1 | +0.333 | +0.333 | 0.443 | 9 constants of 2 terms |
| 4 | C3 constants, 3 terms | bitprod:guard=0,csd_terms=3 | 1 | +0.333 | +0.333 | 0.443 | 9 constants of 3 terms |
| 6 | B1 table |  | 0 | -0.002 | -0.002 | 0.286 | 257 non-zero entries x 7 bit; input 9 bit |
| 6 | C1 CORDIC (smallest) | cordic:guard=3,iters=7 | 1 | -0.068 | -0.068 | 0.585 | 7 iterations, W = 9 |
| 6 | C1 CORDIC (default) | cordic:guard=3 | 1 | -0.037 | -0.037 | 0.354 | 10 iterations, W = 9 |
| 6 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=6 | 1 | +0.002 | +0.002 | 0.453 | 1.64 steps on average, 3 at most, W = 7 |
| 6 | C3 constants, full | bitprod:guard=1 | 1 | +0.220 | +0.220 | 0.404 | 9 constants, W = 7 |
| 6 | C3 constants, fewest terms | bitprod:guard=1,csd_terms=3 | 1 | +0.220 | +0.220 | 0.404 | 9 constants of 3 terms, W = 7 |
| 6 | C3 constants, 2 terms | bitprod:guard=1,csd_terms=2 | 2 | -0.037 | -0.037 | 0.488 | 9 constants of 2 terms |
| 6 | C3 constants, 3 terms | bitprod:guard=1,csd_terms=3 | 1 | +0.220 | +0.220 | 0.404 | 9 constants of 3 terms |
| 8 | B1 table |  | 0 | +0.024 | +0.024 | 0.290 | 257 non-zero entries x 9 bit; input 9 bit |
| 8 | C1 CORDIC (smallest) | cordic:guard=4,iters=9 | 1 | +0.024 | +0.024 | 0.580 | 9 iterations, W = 12 |
| 8 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.118 | +0.118 | 0.373 | 12 iterations, W = 11 |
| 8 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=8 | 1 | -0.162 | -0.162 | 0.512 | 2.30 steps on average, 4 at most, W = 9 |
| 8 | C3 constants, full | bitprod:guard=1 | 1 | +0.024 | +0.024 | 0.366 | 9 constants, W = 9 |
| 8 | C3 constants, fewest terms | bitprod:guard=1,csd_terms=3 | 1 | +0.024 | +0.024 | 0.366 | 9 constants of 3 terms, W = 9 |
| 8 | C3 constants, 2 terms | bitprod:guard=1,csd_terms=2 | 7 | -1.151 | -1.151 | 1.630 | 9 constants of 2 terms |
| 8 | C3 constants, 3 terms | bitprod:guard=1,csd_terms=3 | 1 | +0.024 | +0.024 | 0.366 | 9 constants of 3 terms |

## r3: general e^-x: x = n 2^-F in [0, 8), output precision Fo = F

| Fo | method | setting | max | bias | bias 2 tau | rms | work per evaluation |
|---|---|---|---|---|---|---|---|
| 8 | B1 table |  | 0 | -0.036 | -0.010 | 0.284 | 1598 non-zero entries x 9 bit; input 11 bit |
| 8 | C1 CORDIC (smallest) | cordic:guard=4,iters=9 | 1 | -0.030 | +0.015 | 0.325 | 9 iterations, W = 12 |
| 8 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.001 | +0.113 | 0.299 | 12 iterations, W = 11 |
| 8 | C2 recoding CORDIC (smallest) | recode:guard=1,stop_bits=8 | 1 | -0.036 | -0.024 | 0.311 | 2.38 steps on average, 5 at most, W = 9 |
| 8 | C3 constants, full | bitprod:guard=1 | 1 | -0.130 | -0.160 | 0.318 | 11 constants, W = 9 |
| 8 | C3 constants, fewest terms | bitprod:guard=1,csd_terms=3 | 1 | -0.053 | +0.115 | 0.340 | 11 constants of 3 terms, W = 9 |
| 8 | C3 constants, 2 terms | bitprod:guard=1,csd_terms=2 | 8 | -0.326 | -0.673 | 1.673 | 11 constants of 2 terms |
| 8 | C3 constants, 3 terms | bitprod:guard=1,csd_terms=3 | 1 | -0.053 | +0.115 | 0.340 | 11 constants of 3 terms |
| 8 | C3 constants + linear tail | bitprod:guard=1,tail_bits=4 | 1 | +0.044 | +0.195 | 0.329 | 7 constants and one 4-bit tail, W = 9 |
| 12 | B1 table |  | 0 | +0.003 | +0.002 | 0.291 | 32768 non-zero entries x 13 bit; input 15 bit |
| 12 | C1 CORDIC (smallest) | cordic:guard=5,iters=13 | 1 | +0.007 | +0.024 | 0.325 | 13 iterations, W = 17 |
| 12 | C1 CORDIC (default) | cordic:guard=3 | 1 | +0.022 | +0.067 | 0.309 | 16 iterations, W = 15 |
| 12 | C2 recoding CORDIC (smallest) | recode:guard=2,stop_bits=13 | 1 | -0.045 | -0.187 | 0.322 | 4.40 steps on average, 7 at most, W = 14 |
| 12 | C3 constants, full | bitprod:guard=2 | 1 | -0.087 | -0.251 | 0.325 | 15 constants, W = 14 |
| 12 | C3 constants, fewest terms | bitprod:guard=2,csd_terms=5 | 1 | -0.083 | -0.234 | 0.335 | 15 constants of 5 terms, W = 14 |
| 12 | C3 constants, 2 terms | bitprod:guard=2,csd_terms=2 | 127 | -4.098 | -8.972 | 26.015 | 15 constants of 2 terms |
| 12 | C3 constants, 3 terms | bitprod:guard=2,csd_terms=3 | 16 | +1.253 | +4.818 | 3.607 | 15 constants of 3 terms |
| 12 | C3 constants + linear tail | bitprod:guard=2,tail_bits=6 | 1 | +0.029 | -0.081 | 0.311 | 9 constants and one 6-bit tail, W = 14 |

