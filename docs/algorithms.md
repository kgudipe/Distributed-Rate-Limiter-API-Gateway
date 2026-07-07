# Rate-Limiting Algorithms

## Token Bucket

State: `tokens`, `last_refill_ms`.

Each request refills based on elapsed time and then consumes one token if available. This allows
short bursts up to bucket capacity while preserving the configured average rate.

## Fixed Window

State: one counter per policy, API key, and window timestamp.

This is cheap and easy to reason about, but clients can burst near a window boundary. It is included
for comparison and benchmarks.

## Sliding Window Counter

State: current and previous fixed-window counters.

The decision uses a weighted previous-window count plus the current-window count. It smooths fixed
window boundary behavior with O(1) memory, but it remains an approximation.

