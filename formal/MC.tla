---- MODULE MC ----
\* Model instance: batches 1 and 2 share base generation 0, batch 3 builds on generation 1.
\* Two workers, fencing tokens up to 3.
EXTENDS ReleaseKernel, TLC
MCBase == (1 :> 0) @@ (2 :> 0) @@ (3 :> 1)
====
