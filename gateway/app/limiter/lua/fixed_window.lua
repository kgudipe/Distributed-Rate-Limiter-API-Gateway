-- KEYS[1] = rl:{policy_id}:{api_key_id}:fw:{window}
-- ARGV: limit, window_seconds
local limit = tonumber(ARGV[1])
local window_seconds = tonumber(ARGV[2])

local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('EXPIRE', KEYS[1], window_seconds)
end

local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
  ttl = window_seconds
end

local allowed = 0
if current <= limit then
  allowed = 1
end

local remaining = math.max(0, limit - current)
return {allowed, remaining, ttl}

