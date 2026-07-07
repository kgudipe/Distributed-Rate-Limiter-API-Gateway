-- KEYS[1] = current window key
-- KEYS[2] = previous window key
-- ARGV: limit, window_seconds, now_ms
local limit = tonumber(ARGV[1])
local window_seconds = tonumber(ARGV[2])
local now_ms = tonumber(ARGV[3])
local window_ms = window_seconds * 1000

local current_count = redis.call('INCR', KEYS[1])
if current_count == 1 then
  redis.call('PEXPIRE', KEYS[1], window_ms * 2)
end

local previous_count = tonumber(redis.call('GET', KEYS[2])) or 0
local elapsed_in_window = now_ms % window_ms
local previous_weight = (window_ms - elapsed_in_window) / window_ms
local estimated = current_count + (previous_count * previous_weight)

local allowed = 0
if estimated <= limit then
  allowed = 1
end

local remaining = math.max(0, math.floor(limit - estimated))
local retry_after_ms = 0
if allowed == 0 then
  retry_after_ms = math.ceil(window_ms - elapsed_in_window)
end

return {allowed, remaining, retry_after_ms}

