-- KEYS[1] = rl:{policy_id}:{api_key_id}:tb
-- ARGV: capacity, refill_rate_per_sec, now_ms, cost
local bucket = redis.call('HMGET', KEYS[1], 'tokens', 'last_refill_ms')
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])

local tokens = tonumber(bucket[1]) or capacity
local last = tonumber(bucket[2]) or now

tokens = math.min(capacity, tokens + (now - last) / 1000.0 * rate)

local allowed = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'last_refill_ms', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(capacity / rate * 2000))

local retry_after_ms = 0
if allowed == 0 then
  retry_after_ms = math.ceil((cost - tokens) / rate * 1000)
end

local remaining = math.floor(tokens)
return {allowed, remaining, retry_after_ms}

